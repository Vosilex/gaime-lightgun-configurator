import threading
import time
from typing import Callable, Protocol

from gaime.config import Profile


class Output(Protocol):
    def move(self, px: float, py: float) -> None: ...
    def mouse(self, button: str, down: bool) -> None: ...
    def key(self, vk: int, down: bool) -> None: ...
    def joy_button(self, n: int, down: bool) -> None: ...
    def offscreen_fire(self, down: bool) -> None: ...
    def set_monitor(self, rect: tuple[int, int, int, int]) -> None: ...


class Mapper:
    def __init__(self, profile: Profile, output: Output, sleep=time.sleep,
                 begin_offscreen: Callable[[], None] = lambda: None,
                 end_offscreen: Callable[[], None] = lambda: None,
                 offscreen_point: tuple[float, float] = (-1, 0),
                 toggle_pause: Callable[[], None] = lambda: None):
        self.profile = profile
        self.output = output
        self._sleep = sleep
        self._begin = begin_offscreen
        self._end = end_offscreen
        self.offscreen_point = offscreen_point
        self._toggle_pause = toggle_pause
        self._held: set[tuple[str, str | int]] = set()
        self._held_lock = threading.Lock()
        self._shot_lock = threading.Lock()

    def is_pause(self, name: str) -> bool:
        a = self.profile.mapping.get(name)
        return a is not None and a.kind == "pause"

    def is_offscreen(self, name: str) -> bool:
        a = self.profile.mapping.get(name)
        return a is not None and a.kind == "offscreen"

    def _press(self, out: tuple[str, str | int], down: bool) -> None:
        with self._held_lock:
            if down:
                self._held.add(out)
            elif out in self._held:
                self._held.discard(out)
            else:
                return  # already released (e.g. by release_all)
        self._emit(out, down)

    def _emit(self, out: tuple[str, str | int], down: bool) -> None:
        kind, value = out
        if kind == "mouse":
            self.output.mouse(value, down)
        elif kind == "joy":
            self.output.joy_button(value, down)
        else:
            self.output.key(value, down)

    def on_input(self, name: str, down: bool) -> None:
        a = self.profile.mapping.get(name)
        if a is None or a.kind == "none":
            return
        if a.kind == "mouse":
            self._press(("mouse", a.value), down)
        elif a.kind == "key":
            self._press(("key", int(a.value, 16)), down)
        elif a.kind == "joy":
            self._press(("joy", int(a.value)), down)
        elif a.kind == "pause":
            if down:
                self._toggle_pause()
        elif a.kind == "offscreen" and down:
            if self._shot_lock.acquire(blocking=False):  # drop presses while a shot is running
                try:
                    self._offscreen_shot()
                finally:
                    self._shot_lock.release()

    def release_all(self, kind: str | None = None) -> None:
        """Send 'up' for everything held, or only for outputs of one kind ("mouse", "key", "joy")."""
        with self._held_lock:
            held = {o for o in self._held if kind is None or o[0] == kind}
            self._held -= held
        for out in held:
            self._emit(out, False)

    def _offscreen_shot(self) -> None:
        self._begin()
        try:
            if getattr(self.output, "offscreen_needs_move", True):  # cursor: click outside; joystick: reload button
                self.output.move(*self.offscreen_point)
            self.output.offscreen_fire(True)
            self._sleep(self.profile.offscreen_hold_ms / 1000)
            self.output.offscreen_fire(False)
            self._sleep(self.profile.offscreen_settle_ms / 1000)
        finally:
            self._end()
