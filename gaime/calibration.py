import statistics
from collections import deque

import numpy as np

TARGETS_FRAC = [(fx, fy) for fy in (0.1, 0.5, 0.9) for fx in (0.1, 0.5, 0.9)]
MIN_SPAN = 500


class CalibrationError(Exception):
    pass


def _normaliser(pts: np.ndarray) -> np.ndarray:
    c = pts.mean(axis=0)
    d = np.sqrt(((pts - c) ** 2).sum(axis=1)).mean()
    s = np.sqrt(2) / d if d > 0 else 1.0
    return np.array([[s, 0, -s * c[0]], [0, s, -s * c[1]], [0, 0, 1]])


def fit_homography(raw: list[tuple[float, float]], screen: list[tuple[float, float]]) -> list[list[float]]:
    if len(raw) != len(screen) or len(raw) < 4:
        raise CalibrationError("Potrzeba co najmniej 4 par punktów")
    r = np.asarray(raw, float)
    s = np.asarray(screen, float)
    span = r.max(axis=0) - r.min(axis=0)
    if span.min() < MIN_SPAN:
        raise CalibrationError("Punkty kalibracji są zbyt blisko siebie")
    tr, ts = _normaliser(r), _normaliser(s)
    rn = (tr @ np.c_[r, np.ones(len(r))].T).T
    sn = (ts @ np.c_[s, np.ones(len(s))].T).T
    a = []
    for (x, y, _), (u, v, _) in zip(rn, sn):
        a.append([-x, -y, -1, 0, 0, 0, u * x, u * y, u])
        a.append([0, 0, 0, -x, -y, -1, v * x, v * y, v])
    _, sv, vt = np.linalg.svd(np.asarray(a))
    if sv[-2] / sv[0] < 1e-8:
        raise CalibrationError("Punkty kalibracji są współliniowe")
    hn = vt[-1].reshape(3, 3)
    h = np.linalg.inv(ts) @ hn @ tr
    if abs(h[2, 2]) < 1e-12:
        raise CalibrationError("Nieprawidłowa kalibracja")
    h = h / h[2, 2]
    return [[float(v) for v in row] for row in h]


def apply_homography(h: list[list[float]], x: float, y: float) -> tuple[float, float]:
    w = h[2][0] * x + h[2][1] * y + h[2][2]
    return ((h[0][0] * x + h[0][1] * y + h[0][2]) / w,
            (h[1][0] * x + h[1][1] * y + h[1][2]) / w)


def error_pct(h: list[list[float]], raw: tuple[float, float], target: tuple[float, float], width: float) -> float:
    x, y = apply_homography(h, *raw)
    return 100 * ((x - target[0]) ** 2 + (y - target[1]) ** 2) ** 0.5 / width


class CalibrationSession:
    """Collects one steady pre-trigger sample per target, then fits the homography.

    feed() returns None or an event: ("accepted", i), ("rejected", i), ("done", H), ("error", message).
    """

    def __init__(self, targets_px: list[tuple[float, float]]):
        self.targets = list(targets_px)
        self.points: list[tuple[float, float]] = []
        self._buf: deque = deque(maxlen=400)
        self._prev_trigger = False

    @property
    def index(self) -> int:
        return len(self.points)

    def undo(self) -> None:
        if self.points:
            self.points.pop()

    def feed(self, t: float, x: int, y: int, trigger: bool):
        pressed = trigger and not self._prev_trigger
        self._prev_trigger = trigger
        if not pressed:
            self._buf.append((t, x, y))
            return None
        sample = select_sample(list(self._buf), t)
        if sample is None:
            return ("rejected", self.index)
        self.points.append(sample)
        if self.index < len(self.targets):
            return ("accepted", self.index - 1)
        try:
            h = fit_homography(self.points, self.targets)
        except CalibrationError as e:
            self.points.clear()
            return ("error", str(e))
        return ("done", h)


def select_sample(samples: list[tuple[float, int, int]], press_t: float, window: float = 0.1,
                  max_spread: int = 150, min_count: int = 5) -> tuple[float, float] | None:
    win = [(x, y) for t, x, y in samples if press_t - window <= t < press_t]
    if len(win) < min_count:
        return None
    xs, ys = [p[0] for p in win], [p[1] for p in win]
    if max(xs) - min(xs) > max_spread or max(ys) - min(ys) > max_spread:
        return None
    return statistics.median(xs), statistics.median(ys)
