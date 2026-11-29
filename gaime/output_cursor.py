import ctypes
import ctypes.wintypes as wt

from gaime.geometry import to_absolute, virtual_desktop

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000
KEYEVENTF_KEYUP = 0x0002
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

    def __init__(self, vdesk=virtual_desktop):
        self._vdesk = vdesk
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

    def move(self, px: float, py: float) -> None:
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
        pass  # SendInput works on the whole virtual desktop

    def key(self, vk: int, down: bool) -> None:
        inp = INPUT(type=INPUT_KEYBOARD)
        inp.u.ki = KEYBDINPUT(vk, self._map_vk(vk, 0), 0 if down else KEYEVENTF_KEYUP, 0, 0)
        self._emit(inp)
