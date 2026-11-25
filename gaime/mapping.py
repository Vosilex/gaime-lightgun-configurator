import time
from typing import Callable, Protocol

from gaime.config import Profile


class Output(Protocol):
    def move(self, px: float, py: float) -> None: ...
    def mouse(self, button: str, down: bool) -> None: ...
    def key(self, vk: int, down: bool) -> None: ...


class Mapper:
    def __init__(self, profile: Profile, output: Output, sleep=time.sleep,
                 begin_offscreen: Callable[[], None] = lambda: None,
                 end_offscreen: Callable[[], None] = lambda: None,
                 offscreen_point: tuple[float, float] = (-1, 0)):
        self.profile = profile
        self.output = output
        self._sleep = sleep
        self._begin = begin_offscreen
        self._end = end_offscreen
        self.offscreen_point = offscreen_point

    def is_offscreen(self, name: str) -> bool:
        a = self.profile.mapping.get(name)
        return a is not None and a.kind == "offscreen"

    def on_input(self, name: str, down: bool) -> None:
        a = self.profile.mapping.get(name)
        if a is None or a.kind == "none":
            return
        if a.kind == "mouse":
            self.output.mouse(a.value, down)
        elif a.kind == "key":
            self.output.key(int(a.value, 16), down)
        elif a.kind == "offscreen" and down:
            self._offscreen_shot()

    def _offscreen_shot(self) -> None:
        self._begin()
        try:
            self.output.move(*self.offscreen_point)
            self.output.mouse("left", True)
            self._sleep(self.profile.offscreen_hold_ms / 1000)
            self.output.mouse("left", False)
            self._sleep(self.profile.offscreen_settle_ms / 1000)
        finally:
            self._end()
