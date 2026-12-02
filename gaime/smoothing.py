"""Optional aim smoothing: a One Euro filter (Casiez et al., 2012) on the gun's raw coordinates.

It adapts to speed: while the gun is held on a target it smooths strongly (hand tremor), during a fast
sweep it barely smooths, so the lag stays small. Strength 1-10 sets both (stronger = smoother, more lag).
"""
import math

STRENGTH_MIN, STRENGTH_MAX, STRENGTH_DEFAULT = 1, 10, 5
D_CUTOFF = 1.0  # Hz, smoothing of the speed estimate
GAP_S = 0.5  # no report for this long (gun lost the screen): start over instead of gliding; shorter gaps
# happen during normal aiming when the gun sees the screen poorly (measured up to 0.26 s)
FALLBACK_DT = 1 / 200  # the gun's usual report interval, if two reports share a timestamp


def min_cutoff(strength: int) -> float:
    """Hz: 3.0 at strength 1 down to 0.3 at strength 10 (lower = smoother)."""
    return 3.0 * 0.1 ** ((strength - STRENGTH_MIN) / (STRENGTH_MAX - STRENGTH_MIN))


def beta(strength: int) -> float:
    """How fast the smoothing gives way to speed: 0.02 at strength 1 down to 0.002 at 10 (lower = smoother).
    Tuned on a hand-held measurement: strength 5 halves the tremor; 10 lags ~20 px at the end of a fast sweep."""
    return 0.02 * 0.1 ** ((strength - STRENGTH_MIN) / (STRENGTH_MAX - STRENGTH_MIN))


def _alpha(cutoff: float, dt: float) -> float:
    tau = 1 / (2 * math.pi * cutoff)
    return 1 / (1 + tau / dt)


class _Axis:
    def __init__(self):
        self.value: float | None = None
        self.prev = 0.0  # previous raw value: the speed comes from the raw reports, not the smoothed ones
        self.speed = 0.0

    def add(self, v: float, dt: float, mincut: float, beta: float) -> float:
        if self.value is None:
            self.value, self.prev, self.speed = v, v, 0.0
            return v
        raw_speed = (v - self.prev) / dt
        self.prev = v
        self.speed += _alpha(D_CUTOFF, dt) * (raw_speed - self.speed)
        self.value += _alpha(mincut + beta * abs(self.speed), dt) * (v - self.value)
        return self.value


class AimSmoother:
    def __init__(self, strength: int = STRENGTH_DEFAULT):
        self.strength = strength
        self._x, self._y = _Axis(), _Axis()
        self._t: float | None = None

    def reset(self) -> None:
        self._x, self._y, self._t = _Axis(), _Axis(), None

    def add(self, t: float, x: float, y: float) -> tuple[float, float]:
        if self._t is not None and t - self._t > GAP_S:
            self.reset()
        dt = t - self._t if self._t is not None and t > self._t else FALLBACK_DT
        self._t = t
        mc, b = min_cutoff(self.strength), beta(self.strength)
        return self._x.add(x, dt, mc, b), self._y.add(y, dt, mc, b)
