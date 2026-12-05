import html
import json
import re
import time
from collections import deque
from typing import Callable

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen, QTextDocument
from PySide6.QtWidgets import QWidget

from gaime.calibration import (CANCEL_HOLD_S, TARGETS_FRAC, CalibrationSession, apply_homography,
                               button_action, error_pct)
from gaime.config import default_path
from gaime.geometry import Monitor, pick_screen
from gaime.i18n import t
from gaime.smoothing import STRENGTH_DEFAULT, AimSmoother

RAW_SLEEP = 10000  # (10000, 10000): the gun's camera falling asleep
CHECK_FRAC = [(0.3, 0.3), (0.7, 0.3), (0.3, 0.7), (0.7, 0.7)]
FLASH_MS = 1200
ACCEPT_PCT = 3.0  # owner accepted 1-3% after field measurement
TEXT_PT, KEYS_PT = 22, 20  # calibration screen texts / key hint lines


def keys_html(text: str) -> str:
    """'Gun: [B] — redo' -> grey centred HTML with each [key] in bold white."""
    body = re.sub(r"\[([^\]]+)\]", r"<b style='color:white'>\1</b>", html.escape(text, quote=False))
    body = re.sub(r" {2,}", lambda m: "&nbsp;" * len(m.group()), body)
    return f"<div align='center' style='color:#aaaaaa'>{body}</div>"


def _screen_for(monitor: Monitor):
    # QScreen.name() is the monitor's friendly name on Windows, not \\.\DISPLAYn, so match by geometry.
    screens = QGuiApplication.screens()
    geoms = [(s.geometry().x(), s.geometry().y(), s.geometry().width(), s.geometry().height(),
              s.devicePixelRatio()) for s in screens]
    i = pick_screen(geoms, monitor)
    return screens[i] if i is not None else QGuiApplication.primaryScreen()


class CalibrationWindow(QWidget):
    def __init__(self, engine, port_id: str, monitor: Monitor,
                 on_done: Callable[[list[list[float]] | None], None], test_only: list[list[float]] | None = None,
                 smoothing: bool = False, smoothing_strength: int = STRENGTH_DEFAULT):
        """test_only: skip the targets and check this saved calibration on the 4 test targets; it is never changed
        (on_done always gets None). There the crosshair can be smoothed like in games (A toggles it, starting from
        the tab's setting); the error % is always measured on the raw shot, so it judges the calibration alone."""
        super().__init__()
        self.engine, self.port_id, self.mon, self.on_done = engine, port_id, monitor, on_done
        self.test_only = test_only
        self.smoothing = bool(test_only) and smoothing
        self.smoother = AimSmoother(smoothing_strength)
        self.targets = [(monitor.x + fx * monitor.w, monitor.y + fy * monitor.h) for fx, fy in TARGETS_FRAC]
        self.checks = [(monitor.x + fx * monitor.w, monitor.y + fy * monitor.h) for fx, fy in CHECK_FRAC]
        self._queue: deque = deque()
        self._finished = False
        self._restart()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setCursor(Qt.BlankCursor)
        self.setGeometry(_screen_for(monitor).geometry())
        self._pause_down_at: float | None = None
        engine.set_raw_listener(lambda ts, x, y, trig: self._queue.append((ts, x, y, trig)), port=port_id)
        # gun buttons drive the calibration with fixed roles, whatever the profile maps them to
        engine.set_button_listener(lambda port, b, down: self._queue.append(("button", b, down, time.monotonic())),
                                   port=port_id)
        self._timer = QTimer(self, interval=10, timeout=self._drain)
        self._timer.start()
        self.showFullScreen()
        self.activateWindow()

    # state -------------------------------------------------------------------------
    def _restart(self) -> None:
        self.session = CalibrationSession(self.targets)
        self.h = self.test_only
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
        while self._queue and not self._finished:
            item = self._queue.popleft()
            if item[0] == "button":
                self._button(item[1], item[2], item[3])
            elif self.h is None:
                self._feed_calibration(*item)
            else:
                self._feed_test(*item[1:], ts=item[0])
        if self._pause_down_at is not None and time.monotonic() - self._pause_down_at >= CANCEL_HOLD_S:
            self._finish(None)
            return
        self.update()

    def _button(self, button: str, down: bool, at: float) -> None:
        action = button_action("targets" if self.h is None else "test", button)
        if action == "cancel_hold":
            self._pause_down_at = at if down else None
        elif not down or action is None:
            return
        elif action == "undo":
            self.session.undo()
        elif action == "save":
            if self.test_only:  # test only: nothing to save; A toggles the smoothing
                self._toggle_smoothing()
            else:
                self._finish(self.h)
        elif action == "restart":
            self._restart()  # test only: clears the shots

    def _feed_calibration(self, ts, x, y, trig) -> None:
        ev = self.session.feed(ts, x, y, trig)
        if ev is None:
            return
        kind = ev[0]
        if kind == "rejected":
            self._flash(t("cal.rejected"))
        elif kind == "repeat":
            self._flash(t("cal.repeat", n=ev[1] + 1))
        elif kind == "error":
            self._flash(t("cal.error", msg=ev[1]))
        elif kind == "done":
            self.h = ev[1]
            self._prev_trig = trig

    def _toggle_smoothing(self) -> None:
        self.smoothing = not self.smoothing
        self.smoother.reset()

    def _feed_test(self, x, y, trig, ts=None) -> None:
        if x == RAW_SLEEP and y == RAW_SLEEP:  # the camera fell asleep: not an aim point (the engine skips it too)
            self.smoother.reset()
            return
        raw_point = apply_homography(self.h, x, y)
        if self.smoothing:
            sx, sy = self.smoother.add(time.monotonic() if ts is None else ts, x, y)
            self.cursor = apply_homography(self.h, sx, sy)
        else:
            self.cursor = raw_point
        if trig and not self._prev_trig:
            self.shots.append(raw_point)
            i = min(range(len(self.checks)), key=lambda k: (self.checks[k][0] - self.cursor[0]) ** 2
                    + (self.checks[k][1] - self.cursor[1]) ** 2)
            self.check_err[i] = error_pct(self.h, (x, y), self.checks[i], self.mon.w)
        self._prev_trig = trig

    def _write_diagnostics(self, saved: bool) -> None:
        try:
            d = self.session.diagnostics()
            d.update(saved=saved, monitor=[self.mon.device, self.mon.x, self.mon.y, self.mon.w, self.mon.h],
                     checks=self.checks, check_err_pct=self.check_err, homography=self.h)
            path = default_path().with_name("last_calibration.json")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(d, indent=1), encoding="utf-8")
        except (OSError, TypeError, ValueError):
            pass

    def _finish(self, result) -> None:
        if self._finished:
            return
        self._finished = True
        if self.test_only is None:  # keep the last real calibration's diagnostics
            self._write_diagnostics(saved=result is not None)
        self.engine.set_raw_listener(None)
        self.engine.set_button_listener(None)
        self._timer.stop()
        self.close()
        self.on_done(result)

    # input ---------------------------------------------------------------------------
    def keyPressEvent(self, e) -> None:
        k = e.key()
        if k == Qt.Key_Escape:
            self._finish(None)
        elif self.h is None and k == Qt.Key_Backspace:
            self.session.undo()
        elif self.h is not None and not self.test_only and k in (Qt.Key_Return, Qt.Key_Enter):
            self._finish(self.h)
        elif self.test_only and k in (Qt.Key_Return, Qt.Key_Enter):
            self._toggle_smoothing()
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
        r = self.rect().adjusted(40, int(self.height() * y_frac), -40, 0)
        p.drawText(r, Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, text)

    def _keys_text(self, p: QPainter, y_frac: float, text: str) -> None:
        """Grey hint line with the key names in bold white (wraps on narrow screens)."""
        doc = QTextDocument()
        doc.setDefaultFont(QFont("Segoe UI", KEYS_PT))
        doc.setHtml(keys_html(text))
        doc.setTextWidth(self.width() - 80)
        p.save()
        p.translate(40, int(self.height() * y_frac))
        doc.drawContents(p)
        p.restore()

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("black"))
        p.setFont(QFont("Segoe UI", TEXT_PT))
        if self.h is None:
            i = self.session.index
            self._target(p, self._local(*self.targets[i]), "white")
            self._text(p, 0.2, t("cal.target", n=i + 1, total=len(self.targets)))
            self._keys_text(p, 0.26, t("cal.keys"))
        else:
            for k, c in enumerate(self.checks):
                err = self.check_err[k]
                color = "#888888" if err is None else ("#4caf50" if err <= ACCEPT_PCT else "#f44336")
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
            self._text(p, 0.12, t("cal.test"))
            self._keys_text(p, 0.18, t("cal.check_keys" if self.test_only else "cal.test_keys"))
            if self.test_only:
                state = t("cal.smoothing_on", n=self.smoother.strength) if self.smoothing else t("cal.smoothing_off")
                self._text(p, 0.9, state, "#00bcd4" if self.smoothing else "#aaaaaa")
        if self._pause_down_at is not None:
            self._text(p, 0.38, t("cal.cancelling"), "#f44336")
        if self.msg:
            self._text(p, 0.32, self.msg, "#ff9800")
