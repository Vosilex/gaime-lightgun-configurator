"""Velocity aiming for an Xbox pad stick, for games where the stick moves the crosshair at a speed
(most PC games) instead of placing it (lightgun emulators).

The game's crosshair position is unknown, so it is estimated: the stick deflection we sent, times the game's
crosshair speed at full deflection, integrated over time. Every tick the stick is deflected so the estimate
catches up with the gun's aim point within about CATCH_UP_S. Movement that cannot be delivered at once (the gun
lost the screen for a moment during a fast move, sparse reports during a slow move, the stick already at full
deflection) is delivered a moment later instead of being lost. A still gun that has been caught up with leaves the
stick centred. Sensitivity scales the assumed game speed; errors of that assumption still make the crosshair drift.
"""

CATCH_UP_S = 0.05  # the estimate closes the gap to the aim point with this time constant
FULL_SPEED_SCREENS = 2.0  # at sensitivity 1.0, full deflection = the game's crosshair crossing the screen in half a second
SNAP_PX = 0.5  # closer than this to the aim point: stick centred
MAX_DT = 0.05  # a late tick (busy machine) is not integrated beyond this
SCALE_MIN, SCALE_MAX, SCALE_DEFAULT = 0.1, 5.0, 1.0
DEADZONE_MAX, DEADZONE_DEFAULT = 40, 20  # % of the stick the game ignores; small moves start just past it


class VelocityStick:
    def __init__(self, scale: float = SCALE_DEFAULT, deadzone: float = DEADZONE_DEFAULT / 100):
        self.scale = scale
        self.deadzone = deadzone  # 0..1
        self._w, self._h = 1.0, 1.0
        self.reset()

    def set_screen(self, w: float, h: float) -> None:
        self._w, self._h = max(w, 1.0), max(h, 1.0)

    def reset(self) -> None:
        self._target: tuple[float, float] | None = None  # the gun's aim point, pixels
        self._est: tuple[float, float] | None = None  # where the game's crosshair should be, pixels
        self._lin = (0.0, 0.0)  # the speed we last asked for, as a fraction of full speed (before the deadzone)
        self._t: float | None = None

    def add(self, t: float, x: float, y: float) -> None:
        self._target = (x, y)
        if self._est is None:
            self._est = (x, y)  # start: assume the crosshair is where the gun points

    def _full_speed(self) -> tuple[float, float]:
        """Assumed crosshair speed at full deflection, px/s per axis."""
        k = FULL_SPEED_SCREENS / self.scale
        return k * self._w, k * self._h

    def deflection(self, now: float) -> tuple[float, float]:
        """Stick (x, y) in -1..1, y up = +1."""
        fx, fy = self._full_speed()
        if self._est is not None and self._t is not None:
            dt = min(max(now - self._t, 0.0), MAX_DT)
            self._est = (self._est[0] + self._lin[0] * fx * dt, self._est[1] + self._lin[1] * fy * dt)
        self._t = now
        if self._target is None:
            self._lin = (0.0, 0.0)
            return 0.0, 0.0
        gx, gy = self._target[0] - self._est[0], self._target[1] - self._est[1]
        if abs(gx) < SNAP_PX and abs(gy) < SNAP_PX:
            self._lin = (0.0, 0.0)
            return 0.0, 0.0
        vx, vy = gx / CATCH_UP_S / fx, gy / CATCH_UP_S / fy  # fraction of full speed, screen y down
        m = (vx * vx + vy * vy) ** 0.5
        if m > 1.0:
            vx, vy, m = vx / m, vy / m, 1.0
        self._lin = (vx, vy)
        out = self.deadzone + (1 - self.deadzone) * m  # past the game's deadzone, then linear
        return vx / m * out, -vy / m * out
