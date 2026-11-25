"""Field measurement tool (plan Task 1). Read-only: never writes to the gun.

Usage: .venv\\Scripts\\python tools\\measure.py <distance-label>   e.g. 1m
Shows targets full-screen on the primary monitor; aim, hold steady, pull the trigger.
Then 4 off-screen shots. Writes tools/measure-<label>.csv and prints a summary.
"""
import csv
import statistics
import sys
import threading
import time
from collections import deque
from pathlib import Path

import hid
import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QApplication, QWidget

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gaime.constants import PID, TOUCH_INTERFACE, VID  # noqa: E402
from gaime.report import parse_touch  # noqa: E402

GRID = [(fx, fy) for fy in (0.1, 0.5, 0.9) for fx in (0.1, 0.5, 0.9)]
EDGE = [(0.02, 0.02), (0.98, 0.02), (0.02, 0.98), (0.98, 0.98),
        (0.5, 0.02), (0.98, 0.5), (0.5, 0.98), (0.02, 0.5)]
OFFSCREEN = ["LEWO", "PRAWO", "GÓRA", "DÓŁ"]


class Reader(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.buf = deque(maxlen=4000)  # (t, x, y, trigger)
        self.presses = deque()
        self.error = None

    def run(self):
        path = next((d["path"] for d in hid.enumerate(VID, PID)
                     if d["interface_number"] == TOUCH_INTERFACE), None)
        if path is None:
            self.error = "Nie znaleziono pistoletu"
            return
        dev = hid.device()
        try:
            dev.open_path(path)
        except OSError as e:
            self.error = f"Nie można otworzyć pistoletu (HidHide?): {e}"
            return
        prev = False
        while True:
            try:
                r = dev.read(64, 200)
            except OSError as e:
                self.error = f"Błąd odczytu: {e}"
                return
            s = parse_touch(r) if r else None
            if s is None:
                continue
            t = time.monotonic()
            self.buf.append((t, s.x, s.y, s.trigger))
            if s.trigger and not prev:
                self.presses.append(t)
            prev = s.trigger


def window(buf, t0, t1):
    return [b for b in list(buf) if t0 <= b[0] < t1]


def fit_h(raw, scr):
    a = []
    for (x, y), (u, v) in zip(raw, scr):
        a.append([-x, -y, -1, 0, 0, 0, u * x, u * y, u])
        a.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
    _, _, vt = np.linalg.svd(np.array(a, float))
    return vt[-1].reshape(3, 3)


def apply_h(h, x, y):
    p = h @ np.array([x, y, 1.0])
    return p[0] / p[2], p[1] / p[2]


class Measure(QWidget):
    def __init__(self, label):
        super().__init__()
        self.label = label
        scr = QApplication.primaryScreen()
        g = scr.geometry()
        self.dpr = scr.devicePixelRatio()
        self.setGeometry(g)
        self.W, self.H = g.width(), g.height()
        self.targets = [("grid", f) for f in GRID] + [("edge", f) for f in EDGE] + [("off", d) for d in OFFSCREEN]
        self.i = 0
        self.rows = []
        self.pending = None  # press time waiting for 300 ms post window
        self.msg = ""
        self.reader = Reader()
        self.reader.start()
        self.timer = QTimer(self, interval=16, timeout=self.tick)
        self.timer.start()
        self.setWindowFlag(Qt.FramelessWindowHint)
        self.showFullScreen()

    def tick(self):
        rd = self.reader
        if rd.error:
            self.msg = rd.error
        while rd.presses and self.i < len(self.targets) and self.pending is None:
            self.pending = rd.presses.popleft()
        if self.pending is not None and time.monotonic() - self.pending >= 0.3:
            self.record(self.pending)
            self.pending = None
        self.update()

    def record(self, tp):
        kind, what = self.targets[self.i]
        pre = window(self.reader.buf, tp - 0.1, tp)
        post = window(self.reader.buf, tp, tp + 0.3)
        if len(pre) < 3:
            self.msg = "Za mało danych przed strzałem — spróbuj ponownie"
            return
        mx = statistics.median(p[1] for p in pre)
        my = statistics.median(p[2] for p in pre)
        spread = max(max(p[1] for p in pre) - min(p[1] for p in pre),
                     max(p[2] for p in pre) - min(p[2] for p in pre))
        jump = max([max(abs(p[1] - mx), abs(p[2] - my)) for p in post] or [0])
        tx, ty = (what[0] * self.W, what[1] * self.H) if kind != "off" else ("", "")
        self.rows.append(dict(kind=kind, target=str(what), tx=tx, ty=ty, raw_x=mx, raw_y=my,
                              spread=spread, post_jump=jump, n_pre=len(pre)))
        self.msg = f"OK: raw=({mx:.0f},{my:.0f}) rozrzut={spread} skok po spuście={jump:.0f}"
        self.i += 1
        if self.i >= len(self.targets):
            self.finish()

    def finish(self):
        out = Path(__file__).with_name(f"measure-{self.label}.csv")
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(self.rows[0].keys()) + ["err_pct_w"])
            w.writeheader()
            grid = [r for r in self.rows if r["kind"] == "grid"]
            h = fit_h([(r["raw_x"], r["raw_y"]) for r in grid], [(r["tx"], r["ty"]) for r in grid])
            lines = []
            for r in self.rows:
                if r["kind"] != "off":
                    px, py = apply_h(h, r["raw_x"], r["raw_y"])
                    r["err_pct_w"] = round(100 * ((px - r["tx"]) ** 2 + (py - r["ty"]) ** 2) ** 0.5 / self.W, 2)
                else:
                    r["err_pct_w"] = ""
                w.writerow(r)
                lines.append(f'{r["kind"]:5} {r["target"]:14} raw=({r["raw_x"]:.0f},{r["raw_y"]:.0f}) '
                             f'spread={r["spread"]} jump={r["post_jump"]:.0f} err%W={r["err_pct_w"]}')
        print("\n".join(lines))
        print(f"Zapisano {out}")
        QApplication.quit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("black"))
        p.setPen(QColor("white"))
        p.setFont(QFont("Segoe UI", 16))
        if self.i < len(self.targets):
            kind, what = self.targets[self.i]
            if kind == "off":
                text = f"Celuj OBOK ekranu: {what} — i naciśnij spust ({self.i + 1}/{len(self.targets)})"
            else:
                x, y = what[0] * self.W, what[1] * self.H
                p.setPen(QPen(QColor("white"), 2))
                p.drawEllipse(int(x) - 20, int(y) - 20, 40, 40)
                p.drawLine(int(x) - 30, int(y), int(x) + 30, int(y))
                p.drawLine(int(x), int(y) - 30, int(x), int(y) + 30)
                text = f"Wyceluj w środek celu, trzymaj nieruchomo i naciśnij spust ({self.i + 1}/{len(self.targets)})"
            p.drawText(self.rect().adjusted(0, int(self.H * 0.3), 0, 0), Qt.AlignHCenter | Qt.AlignTop, text)
        p.drawText(self.rect().adjusted(0, int(self.H * 0.35), 0, 0), Qt.AlignHCenter | Qt.AlignTop, self.msg)
        p.drawText(self.rect().adjusted(0, 0, 0, -20), Qt.AlignHCenter | Qt.AlignBottom, "Esc — przerwij")

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            QApplication.quit()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    m = Measure(sys.argv[1] if len(sys.argv) > 1 else "test")
    sys.exit(app.exec())
