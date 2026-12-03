import ctypes
import ctypes.wintypes as wt
import threading
import time

from gaime.geometry import to_absolute, virtual_desktop
from gaime.arrow_gestures import ARROWS, ArrowGestures  # noqa: F401 - ARROWS re-exported
from gaime.pad_gesture import WINDOW_DEFAULT_MS

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
# keys a real keyboard sends with the E0 prefix; without the flag their scan code is the numpad one
_EXTENDED_VKS = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B, 0x5C, 0x5D, 0x6F, 0xA3, 0xA5}
_BUTTONS = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040)}
ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _U)]


class CursorOutput:
    """System cursor output via SendInput (absolute, whole virtual desktop)."""

    def __init__(self, vdesk=virtual_desktop, clock=time.monotonic, timer=threading.Timer):
        self._vdesk = vdesk
        self._clock, self._timer = clock, timer
        self._rect = (0, 0, 1, 1)
        self._arrows = ArrowGestures(lambda vk, down: self.key(vk, down), clock, timer)
        self.relative = False  # relative deltas for DirectInput games (e.g. ePSXe's GunCon)
        self.scale = 1.0
        self._last: tuple[float, float] | None = None
        self._rest = [0.0, 0.0]  # sub-pixel remainder carried to the next relative move
        self._send = ctypes.windll.user32.SendInput
        self._send.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
        self._map_vk = ctypes.windll.user32.MapVirtualKeyW

    def _emit(self, inp: INPUT) -> None:
        self._send(1, ctypes.byref(inp), ctypes.sizeof(INPUT))

    def set_relative(self, relative: bool, scale: float = 1.0) -> None:
        self.relative, self.scale = relative, scale
        self._last, self._rest = None, [0.0, 0.0]  # the next move only sets the reference point

    def set_gestures(self, on: bool, threshold_pct: int, window_ms: int = WINDOW_DEFAULT_MS) -> None:
        """Swipe gestures on/off: a fast sweep of the gun taps the arrow key in its direction (games that read
        dodges from fast mouse swipes, e.g. Blue Estate, also take the arrows)."""
        self._arrows.set(on, threshold_pct, window_ms)

    @property
    def gestures(self):
        """The swipe detector while gestures are on, else None."""
        return self._arrows.detector

    def close(self) -> None:
        self._arrows.release()

    def move(self, px: float, py: float) -> None:
        self._arrows.feed(self._rect[2], self._rect[3], px, py)
        if self.relative:
            self._move_relative(px, py)
            return
        ax, ay = to_absolute(px, py, self._vdesk())
        inp = INPUT(type=INPUT_MOUSE)
        inp.u.mi = MOUSEINPUT(ax, ay, 0, MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK, 0, 0)
        self._emit(inp)

    def _move_relative(self, px: float, py: float) -> None:
        if self._last is None:
            self._last = (px, py)
            return
        fx = (px - self._last[0]) * self.scale + self._rest[0]
        fy = (py - self._last[1]) * self.scale + self._rest[1]
        self._last = (px, py)
        dx, dy = round(fx), round(fy)
        self._rest = [fx - dx, fy - dy]
        if dx or dy:
            inp = INPUT(type=INPUT_MOUSE)
            inp.u.mi = MOUSEINPUT(dx, dy, 0, MOUSEEVENTF_MOVE, 0, 0)
            self._emit(inp)

    def mouse(self, button: str, down: bool) -> None:
        flags = _BUTTONS[button][0 if down else 1]
        inp = INPUT(type=INPUT_MOUSE)
        inp.u.mi = MOUSEINPUT(0, 0, 0, flags, 0, 0)
        self._emit(inp)

    def joy_button(self, n: int, down: bool) -> None:
        pass  # the cursor output has no joystick

    def offscreen_fire(self, down: bool) -> None:
        self.mouse("left", down)

    def set_monitor(self, rect: tuple[int, int, int, int]) -> None:
        self._rect = tuple(rect)  # moves use the whole virtual desktop; gestures measure the game monitor

    def key(self, vk: int, down: bool) -> None:
        inp = INPUT(type=INPUT_KEYBOARD)
        flags = (0 if down else KEYEVENTF_KEYUP) | (KEYEVENTF_EXTENDEDKEY if vk in _EXTENDED_VKS else 0)
        inp.u.ki = KEYBDINPUT(vk, self._map_vk(vk, 0), flags, 0, 0)
        self._emit(inp)
