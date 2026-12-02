"""Velocity aiming for an Xbox pad stick, for games where the stick moves the crosshair at a speed
(most PC games) instead of placing it (lightgun emulators).

The stick is deflected in proportion to how fast the gun's aim point moves; a still gun leaves the stick
centred. The gun sends no reports while it is still, so the speed is measured over the last WINDOW_S
seconds at any moment (not only when a report arrives): when reports stop, the speed falls to zero.
It cannot know where the game's crosshair is, so the two drift apart; the player corrects as with a pad.
"""
from collections import deque

WINDOW_S = 0.05  # speed measured over the last 50 ms
FULL_SPEED_SCREENS = 2.0  # at sensitivity 1.0, full deflection = the aim crossing the screen in half a second
SCALE_MIN, SCALE_MAX, SCALE_DEFAULT = 0.1, 5.0, 1.0
DEADZONE_MAX, DEADZONE_DEFAULT = 40, 20  # % of the stick the game ignores; small moves start just past it


class VelocityStick:
    def __init__(self, scale: float = SCALE_DEFAULT, deadzone: float = DEADZONE_DEFAULT / 100):
        self.scale = scale
        self.deadzone = deadzone  # 0..1
        self._w, self._h = 1.0, 1.0
        self._samples: deque[tuple[float, float, float]] = deque()  # (t, x, y) of the aim point in pixels

    def set_screen(self, w: float, h: float) -> None:
        self._w, self._h = max(w, 1.0), max(h, 1.0)

    def reset(self) -> None:
        self._samples.clear()

    def add(self, t: float, x: float, y: float) -> None:
        self._samples.append((t, x, y))
        while len(self._samples) > 2 and self._samples[1][0] <= t - WINDOW_S:
            self._samples.popleft()  # keep one sample at or before the window start

    def _position(self, t: float) -> tuple[float, float] | None:
        """Aim point at time t: the last report at or before t (the gun holds still between reports)."""
        pos = None
        for st, x, y in self._samples:
            if st > t:
                break
            pos = (x, y)
        return pos

    def deflection(self, now: float) -> tuple[float, float]:
        """Stick (x, y) in -1..1, y up = +1."""
        if not self._samples:
            return 0.0, 0.0
        then = self._position(now - WINDOW_S) or self._samples[0][1:]
        cur = self._position(now) or self._samples[-1][1:]
        vx = (cur[0] - then[0]) / WINDOW_S / (FULL_SPEED_SCREENS * self._w) * self.scale
        vy = -(cur[1] - then[1]) / WINDOW_S / (FULL_SPEED_SCREENS * self._h) * self.scale
        m = (vx * vx + vy * vy) ** 0.5
        if m < 1e-3:
            return 0.0, 0.0
        out = self.deadzone + (1 - self.deadzone) * min(m, 1.0)  # past the game's deadzone, then linear
        return vx / m * out, vy / m * out
