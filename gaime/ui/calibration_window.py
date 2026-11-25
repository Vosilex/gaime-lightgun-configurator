from collections import deque
from typing import Callable

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from gaime.calibration import TARGETS_FRAC, CalibrationSession, calibrated_point
from gaime.geometry import Monitor, pick_screen

CHECK_FRAC = [(0.3, 0.3), (0.7, 0.3), (0.3, 0.7), (0.7, 0.7)]
FLASH_MS = 1200


def _screen_for(monitor: Monitor):
    # QScreen.name() is the monitor's friendly name on Windows, not \\.\DISPLAYn, so match by geometry.
    screens = QGuiApplication.screens()
    geoms = [(s.geometry().x(), s.geometry().y(), s.geometry().width(), s.geometry().height(),
              s.devicePixelRatio()) for s in screens]
    i = pick_screen(geoms, monitor)
    return screens[i] if i is not None else QGuiApplication.primaryScreen()


class CalibrationWindow(QWidget):
    def __init__(self, engine, port_id: str, monitor: Monitor,
                 on_done: Callable[[tuple[list[list[float]], list[list[float]]] | None], None]):
        super().__init__()
        self.engine, self.port_id, self.mon, self.on_done = engine, port_id, monitor, on_done
        self.targets = [(monitor.x + fx * monitor.w, monitor.y + fy * monitor.h) for fx, fy in TARGETS_FRAC]
        self.checks = [(monitor.x + fx * monitor.w, monitor.y + fy * monitor.h) for fx, fy in CHECK_FRAC]
        self._queue: deque = deque()
        self._finished = False
        self._restart()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setCursor(Qt.BlankCursor)
        self.setGeometry(_screen_for(monitor).geometry())
        engine.set_raw_listener(lambda t, x, y, trig: self._queue.append((t, x, y, trig)))
        self._timer = QTimer(self, interval=10, timeout=self._drain)
        self._timer.start()
        self.showFullScreen()
        self.activateWindow()

    # state -------------------------------------------------------------------------
    def _restart(self) -> None:
        self.session = CalibrationSession(self.targets)
        self.h = None
        self.shots: list[tuple[float, float]] = []
        self.check_err: list[float | None] = [None] * len(self.checks)
        self.cursor = None
        self._prev_trig = False
        self._flash("")

    def _flash(self, text: str) -> None:
        self.msg = text
        if text:
            QTimer.singleShot(FLASH_MS, lambda t=text: self._clear_flash(t))

    def _clear_flash(self, text: str) -> None:
        if self.msg == text:
            self.msg = ""
            self.update()

    def _drain(self) -> None:
        while self._queue:
            t, x, y, trig = self._queue.popleft()
            if self.h is None:
                self._feed_calibration(t, x, y, trig)
            else:
                self._feed_test(x, y, trig)
        self.update()

    def _feed_calibration(self, t, x, y, trig) -> None:
        ev = self.session.feed(t, x, y, trig)
        if ev is None:
            return
        kind = ev[0]
        if kind == "rejected":
            self._flash("Trzymaj pistolet nieruchomo — spróbuj ponownie")
        elif kind == "repeat":
            self._flash(f"Ten strzał nie pasuje do pozostałych — strzel jeszcze raz w cel {ev[1] + 1}")
        elif kind == "error":
            self._flash(f"Kalibracja nieudana ({ev[1]}) — zaczynamy od nowa")
        elif kind == "done":
            self.h = ev[1]
            self._prev_trig = trig

    def _feed_test(self, x, y, trig) -> None:
        rect = (self.mon.x, self.mon.y, self.mon.w, self.mon.h)
        self.cursor = calibrated_point(self.h, self.session.correction, rect, x, y)
        if trig and not self._prev_trig:
            self.shots.append(self.cursor)
            cx, cy = self.cursor
            i = min(range(len(self.checks)), key=lambda k: (self.checks[k][0] - cx) ** 2 + (self.checks[k][1] - cy) ** 2)
            self.check_err[i] = 100 * ((cx - self.checks[i][0]) ** 2 + (cy - self.checks[i][1]) ** 2) ** 0.5 / self.mon.w
        self._prev_trig = trig

    def _finish(self, result) -> None:
        if self._finished:
            return
        self._finished = True
        self.engine.set_raw_listener(None)
        self._timer.stop()
        self.close()
        self.on_done(result)

    # input ---------------------------------------------------------------------------
    def keyPressEvent(self, e) -> None:
        k = e.key()
        if k == Qt.Key_Escape:
            self._finish(None)
        elif self.h is None and k == Qt.Key_B:
            self.session.undo()
        elif self.h is not None and k in (Qt.Key_Return, Qt.Key_Enter):
            self._finish((self.h, self.session.correction))
        elif self.h is not None and k == Qt.Key_R:
            self._restart()
        self.update()

    def closeEvent(self, e) -> None:
        self._finish(None) if not self._finished else None
        super().closeEvent(e)

    # drawing -------------------------------------------------------------------------
    def _local(self, px: float, py: float) -> QPointF:
        return QPointF((px - self.mon.x) / self.mon.w * self.width(), (py - self.mon.y) / self.mon.h * self.height())

    def _target(self, p: QPainter, pt: QPointF, color: str) -> None:
        p.setPen(QPen(QColor(color), 2))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(pt, 22, 22)
        p.drawLine(QPointF(pt.x() - 34, pt.y()), QPointF(pt.x() + 34, pt.y()))
        p.drawLine(QPointF(pt.x(), pt.y() - 34), QPointF(pt.x(), pt.y() + 34))

    def _text(self, p: QPainter, y_frac: float, text: str, color: str = "white") -> None:
        p.setPen(QColor(color))
        r = self.rect().adjusted(0, int(self.height() * y_frac), 0, 0)
        p.drawText(r, Qt.AlignHCenter | Qt.AlignTop, text)

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("black"))
        p.setFont(QFont("Segoe UI", 16))
        if self.h is None:
            i = self.session.index
            self._target(p, self._local(*self.targets[i]), "white")
            self._text(p, 0.2, f"Wyceluj w środek celu i naciśnij spust ({i + 1}/{len(self.targets)})")
            self._text(p, 0.25, "Esc — anuluj    B — powtórz poprzedni", "#aaaaaa")
        else:
            for k, c in enumerate(self.checks):
                err = self.check_err[k]
                color = "#888888" if err is None else ("#4caf50" if err <= 1.0 else "#f44336")
                self._target(p, self._local(*c), color)
                if err is not None:
                    pt = self._local(*c)
                    p.drawText(QPointF(pt.x() + 30, pt.y() - 30), f"{err:.2f}%")
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#ffc107"))
            for s in self.shots[-50:]:
                p.drawEllipse(self._local(*s), 4, 4)
            if self.cursor:
                self._target(p, self._local(*self.cursor), "#00bcd4")
            self._text(p, 0.12, "Test: strzelaj w szare cele — błąd ≤ 1% szerokości ekranu to wynik dobry")
            self._text(p, 0.17, "Enter — zapisz    R — kalibruj ponownie    Esc — anuluj", "#aaaaaa")
        if self.msg:
            self._text(p, 0.32, self.msg, "#ff9800")
