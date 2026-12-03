"""Swipe gestures as arrow keys, for outputs without a free stick (mouse cursor, vJoy): a fast sweep of the gun taps
the arrow key in its direction for FLICK_S. Games like Blue Estate take dodges from the arrows as well as from
fast mouse swipes, and a clean key press is far easier for them to read than a gun sweep.
"""
import threading
import time

from gaime.pad_gesture import FLICK_S, WINDOW_DEFAULT_MS, SwipeDetector

ARROWS = {"left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28}


class ArrowGestures:
    def __init__(self, key, clock=time.monotonic, timer=threading.Timer):
        self._key = key  # key(vk, down)
        self._clock, self._timer = clock, timer
        self.detector: SwipeDetector | None = None  # None: gestures off
        self._lock = threading.Lock()
        self._held: tuple[int, object] | None = None  # (arrow vk, its release timer)

    def set(self, on: bool, threshold_pct: int, window_ms: int = WINDOW_DEFAULT_MS) -> None:
        if on:
            if self.detector is None:
                self.detector = SwipeDetector()
            self.detector.threshold, self.detector.window = threshold_pct / 100, window_ms / 1000
        else:
            self.detector = None
            self.release()

    def feed(self, w: float, h: float, px: float, py: float) -> None:
        """One aim point (pixels) on a w x h game monitor."""
        if self.detector is None:
            return
        self.detector.set_screen(w, h)
        direction = self.detector.add(self._clock(), px, py)
        if direction:
            self._tap(ARROWS[direction])

    def _tap(self, vk: int) -> None:
        self.release()
        timer = self._timer(FLICK_S, self.release)
        with self._lock:
            self._held = (vk, timer)
        self._key(vk, True)
        timer.daemon = True
        timer.start()

    def release(self) -> None:
        with self._lock:
            held, self._held = self._held, None
        if held is not None:
            held[1].cancel()
            self._key(held[0], False)
