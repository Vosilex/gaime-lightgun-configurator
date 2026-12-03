"""Swipe gestures for an Xbox pad: a fast sweep of the gun flicks the other stick (the one that does not aim)
in the sweep's direction, for games that read dodges and similar moves from a stick flick (Blue Estate: left stick).

A swipe = the aim point travelling at least `threshold` of the screen (along one axis, clearly more than along the
other) within `window` (default WINDOW_S, adjustable per tab). The gun often loses the screen for a moment during a fast sweep, so the window spans
such a gap: the sweep is measured from before the gap to after it.
"""
from collections import deque

WINDOW_MIN_MS, WINDOW_MAX_MS, WINDOW_DEFAULT_MS = 100, 1000, 300  # the sweep must happen within this time
WINDOW_S = WINDOW_DEFAULT_MS / 1000
FLICK_S = 0.15  # how long the stick stays flicked
DOMINANCE = 2.0  # the main axis must be this many times longer than the other one
THRESHOLD_MIN, THRESHOLD_MAX, THRESHOLD_DEFAULT = 10, 90, 40  # % of the screen


class SwipeDetector:
    def __init__(self, threshold_pct: int = THRESHOLD_DEFAULT, window_ms: int = WINDOW_DEFAULT_MS):
        self.threshold = threshold_pct / 100
        self.window = window_ms / 1000  # also the pause after a swipe: the rest of the same sweep is not another
        self._w, self._h = 1.0, 1.0
        self._samples: deque[tuple[float, float, float]] = deque()
        self._quiet_until = float("-inf")

    def set_screen(self, w: float, h: float) -> None:
        self._w, self._h = max(w, 1.0), max(h, 1.0)

    def reset(self) -> None:
        self._samples.clear()
        self._quiet_until = float("-inf")

    def add(self, t: float, x: float, y: float) -> str | None:
        """Feed one aim point (pixels); returns "up" / "down" / "left" / "right" when it completes a swipe."""
        if t < self._quiet_until:  # measure the next swipe from where the cooldown ends
            self._samples.clear()
            self._samples.append((t, x, y))
            return None
        self._samples.append((t, x, y))
        while self._samples and self._samples[0][0] < t - self.window:
            self._samples.popleft()
        _, x0, y0 = self._samples[0]
        dx, dy = (x - x0) / self._w, (y - y0) / self._h
        if abs(dx) >= self.threshold and abs(dx) >= DOMINANCE * abs(dy):
            direction = "right" if dx > 0 else "left"
        elif abs(dy) >= self.threshold and abs(dy) >= DOMINANCE * abs(dx):
            direction = "down" if dy > 0 else "up"
        else:
            return None
        self._samples.clear()
        self._samples.append((t, x, y))
        self._quiet_until = t + self.window
        return direction
