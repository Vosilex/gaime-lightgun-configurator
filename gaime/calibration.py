import statistics
from collections import deque

import numpy as np

TARGETS_FRAC = [(fx, fy) for fy in (0.1, 0.5, 0.9) for fx in (0.1, 0.5, 0.9)]
MIN_SPAN = 500
MAX_RESIDUAL_PCT = 4.0
MAX_REPEATS = 1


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

    feed() returns None or an event: ("accepted", i), ("rejected", i), ("repeat", i) (a steady shot that
    does not fit the others — aimed at the wrong target), ("done", H), ("error", message).
    """

    def __init__(self, targets_px: list[tuple[float, float]], max_residual_pct: float = MAX_RESIDUAL_PCT):
        self.targets = list(targets_px)
        self.points: list[tuple[float, float] | None] = [None] * len(self.targets)
        xs = [t[0] for t in self.targets]
        self._width = (max(xs) - min(xs)) / 0.8 or 1.0  # targets span 10%..90% of the monitor
        self._max_residual = max_residual_pct
        self.repeated: list[int] = []
        self._buf: deque = deque(maxlen=400)
        self._prev_trigger = False

    @property
    def index(self) -> int:
        return next((i for i, p in enumerate(self.points) if p is None), len(self.points))

    def undo(self) -> None:
        i = self.index
        if i > 0:
            self.points[i - 1] = None

    def feed(self, t: float, x: int, y: int, trigger: bool):
        pressed = trigger and not self._prev_trigger
        self._prev_trigger = trigger
        if not pressed:
            self._buf.append((t, x, y))
            return None
        i = self.index
        if i >= len(self.targets):
            return None
        sample = select_sample(list(self._buf), t)
        if sample is None:
            return ("rejected", i)
        self.points[i] = sample
        if self.index < len(self.targets):
            return ("accepted", i)
        try:
            h = fit_homography(self.points, self.targets)
        except CalibrationError as e:
            self.points = [None] * len(self.targets)
            return ("error", str(e))
        self.residuals = [error_pct(h, p, tgt, self._width) for p, tgt in zip(self.points, self.targets)]
        worst = max(range(len(self.residuals)), key=self.residuals.__getitem__)
        if len(self.repeated) < MAX_REPEATS and self.residuals[worst] > self._max_residual:
            self.repeated.append(worst)  # one re-shot per calibration, then the result is accepted
            self.points[worst] = None
            return ("repeat", worst)
        return ("done", h)

    def diagnostics(self) -> dict:
        return {"targets": self.targets, "points": self.points, "repeats": self.repeated,
                "residuals_pct": getattr(self, "residuals", None)}


def select_sample(samples: list[tuple[float, int, int]], press_t: float, window: float = 0.1,
                  max_spread: int = 300, min_count: int = 5) -> tuple[float, float] | None:
    win = [(x, y) for t, x, y in samples if press_t - window <= t < press_t]
    if len(win) < min_count:
        return None
    xs, ys = [p[0] for p in win], [p[1] for p in win]
    if max(xs) - min(xs) > max_spread or max(ys) - min(ys) > max_spread:
        return None
    return statistics.median(xs), statistics.median(ys)


def retarget_homography(h: list[list[float]], old_rect: tuple[float, float, float, float],
                        new_rect: tuple[float, float, float, float]) -> list[list[float]]:
    """Move a calibration to another monitor, keeping positions as fractions of the screen."""
    ox, oy, ow, oh = old_rect
    nx, ny, nw, nh = new_rect
    to_frac = np.array([[1 / ow, 0, -ox / ow], [0, 1 / oh, -oy / oh], [0, 0, 1]])
    from_frac = np.array([[nw, 0, nx], [0, nh, ny], [0, 0, 1]])
    out = from_frac @ to_frac @ np.asarray(h, float)
    out = out / out[2, 2]
    return [[float(v) for v in row] for row in out]


_BUTTON_ACTIONS = {
    "targets": {"B": "undo", "PAUSE": "cancel_hold"},
    "test": {"A": "save", "B": "restart", "PAUSE": "cancel_hold"},
}
CANCEL_HOLD_S = 1.0


def button_action(phase: str, button: str) -> str | None:
    """Fixed calibration-window role of a gun button (ignores the profile's mapping)."""
    return _BUTTON_ACTIONS.get(phase, {}).get(button)
