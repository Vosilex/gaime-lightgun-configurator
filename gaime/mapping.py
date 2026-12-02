import threading
import time
from typing import Callable, Protocol

from gaime.config import Profile


class Output(Protocol):
    def move(self, px: float, py: float) -> None: ...
    def mouse(self, button: str, down: bool) -> None: ...
    def key(self, vk: int, down: bool) -> None: ...
    def joy_button(self, n: int, down: bool) -> None: ...
    def pad_button(self, name: str, down: bool) -> None: ...
    def offscreen_fire(self, down: bool) -> None: ...
    def set_monitor(self, rect: tuple[int, int, int, int]) -> None: ...


class Mapper:
    def __init__(self, profile: Profile, output: Output, sleep=time.sleep,
                 begin_offscreen: Callable[[], None] = lambda: None,
                 end_offscreen: Callable[[], None] = lambda: None,
                 offscreen_point: tuple[float, float] = (-1, 0),
                 toggle_pause: Callable[[], None] = lambda: None,
                 turbo_wait: Callable[[threading.Event, float], bool] = lambda ev, s: ev.wait(s)):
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
        self._turbo_wait = turbo_wait
        self._turbo: dict[str, threading.Event] = {}  # input name -> stop flag of its repeat thread
        self._turbo_lock = threading.Lock()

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
        elif kind == "pad":
            self.output.pad_button(value, down)
        else:
            self.output.key(value, down)

    @staticmethod
    def _output_of(a) -> tuple[str, str | int] | None:
        """The pressable output of an action (mouse button, key, joystick button); None for the others."""
        if a.kind == "mouse":
            return ("mouse", a.value)
        if a.kind == "key":
            return ("key", int(a.value, 16))
        if a.kind == "joy":
            return ("joy", int(a.value))
        if a.kind == "pad":
            return ("pad", a.value)
        return None

    def on_input(self, name: str, down: bool) -> None:
        a = self.profile.mapping.get(name)
        if a is None or a.kind == "none":
            return
        out = self._output_of(a)
        if out is not None:
            if name in self.profile.turbo:
                self._turbo_input(name, out, down)
            else:
                self._press(out, down)
        elif a.kind == "pause":
            if down:
                self._toggle_pause()
        elif a.kind == "offscreen" and down:
            if self._shot_lock.acquire(blocking=False):  # drop presses while a shot is running
                try:
                    self._offscreen_shot()
                finally:
                    self._shot_lock.release()

    def _turbo_input(self, name: str, out: tuple[str, str | int], down: bool) -> None:
        """First press at once, then release/press every half period until the button is let go."""
        with self._turbo_lock:
            stop = self._turbo.pop(name, None)
            if stop is not None:
                stop.set()
            if not down:
                self._press(out, False)
                return
            stop = self._turbo[name] = threading.Event()
            self._press(out, True)
        threading.Thread(target=self._turbo_loop, args=(out, stop), daemon=True).start()

    def _turbo_loop(self, out: tuple[str, str | int], stop: threading.Event) -> None:
        half = 1 / (2 * self.profile.turbo_hz)
        down = True
        while not self._turbo_wait(stop, half):
            with self._turbo_lock:  # never toggle after the button-up / release_all
                if stop.is_set():
                    return
                down = not down
                self._press(out, down)

    def release_all(self) -> None:
        with self._turbo_lock:
            for stop in self._turbo.values():
                stop.set()
            self._turbo.clear()
        with self._held_lock:
            held, self._held = self._held, set()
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
