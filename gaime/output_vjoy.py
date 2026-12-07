"""Gun 2 output: a vJoy virtual joystick (aim -> X/Y axes, buttons -> joystick buttons).

Uses the vJoyInterface.dll installed with vJoy (not bundled: it must match the installed driver).
"""
import ctypes
import logging
import os
import threading
import time

from gaime.arrow_gestures import ARROWS, ArrowGestures
from gaime.pad_gesture import WINDOW_DEFAULT_MS

log = logging.getLogger(__name__)

VJOY_DLL = r"C:\Program Files\vJoy\x64\vJoyInterface.dll"
AXIS_X, AXIS_Y = 0x30, 0x31
AXIS_MAX = 32767
AXIS_CENTRE = 16384
MIN_BUTTONS = 5
GESTURE_BUTTONS = {"up": 7, "down": 8, "left": 9, "right": 10}  # gestures to joystick buttons (instead of arrows)
GESTURE_TARGETS = ("arrows", "buttons")  # arrow keys on the keyboard, or joystick buttons 7-10
RELOAD_BUTTON = 6  # "offscreen shot" on a joystick: bind it to the emulator's Reload input
VJD_OWN, VJD_FREE, VJD_BUSY, VJD_MISSING = 0, 1, 2, 3


def load_vjoy(path: str = VJOY_DLL):
    """The vJoy DLL with prototypes set, or None when vJoy is not installed."""
    if not os.path.isfile(path):
        return None
    try:
        dll = ctypes.WinDLL(path)
    except OSError:
        return None
    u, b, i, lg = ctypes.c_uint, ctypes.c_bool, ctypes.c_int, ctypes.c_long
    for name, args, res in (("vJoyEnabled", [], b), ("GetVJDStatus", [u], i), ("GetVJDAxisExist", [u, u], b),
                            ("GetVJDButtonNumber", [u], i), ("AcquireVJD", [u], b), ("RelinquishVJD", [u], None),
                            ("ResetVJD", [u], b), ("SetAxis", [lg, u, u], b), ("SetBtn", [b, u, ctypes.c_ubyte], b)):
        try:
            fn = getattr(dll, name)
        except AttributeError:  # a vJoy build without this export: treat as not installed
            return None
        fn.argtypes, fn.restype = args, res
    return dll


def existing_devices(dll=None, loader=None) -> list[int]:
    """vJoy devices 1..16 that exist in vJoy's configuration; [] when vJoy is not installed."""
    if dll is None:
        dll = (loader or load_vjoy)()
    try:
        if dll is None or not dll.vJoyEnabled():
            return []
        return [n for n in range(1, 17) if dll.GetVJDStatus(n) != VJD_MISSING]
    except OSError:
        return []


_ARROW_BUTTONS = {ARROWS[d]: n for d, n in GESTURE_BUTTONS.items()}


class VJoyOutput:
    offscreen_needs_move = False  # the axes cover exactly the screen: offscreen = a dedicated button
    def __init__(self, device_id: int = 1, dll=None, send=None, loader=None, clock=time.monotonic,
                 timer=threading.Timer):
        self.device_id = device_id
        self.gesture_target = "arrows"
        self._arrows = ArrowGestures(self._gesture_key, clock, timer)
        self._dll = dll
        self._loader = (loader or (lambda: load_vjoy())) if dll is None else None
        self._send = send
        self._status = "free"  # not used yet (slot without a gun) — poll() decides the real status
        self._acquired = False
        self._rect = (0, 0, 1, 1)
        self._held: set[int] = set()
        self.buttons: int | None = None  # buttons the vJoy device has (None: unknown / no device)

    # status ----------------------------------------------------------------------------------
    def status(self) -> str:
        return self._status

    def poll(self) -> None:
        """Re-check vJoy (it may have been installed or freed meanwhile) and acquire the device if possible."""
        if self._dll is None and self._loader is not None:
            self._dll = self._loader()
        d, dev = self._dll, self.device_id
        try:
            if d is None or not d.vJoyEnabled():
                self._status, self._acquired, self.buttons = "not_installed", False, None
                return
            st = d.GetVJDStatus(dev)
            self.buttons = None if st == VJD_MISSING else d.GetVJDButtonNumber(dev)
            if st == VJD_MISSING:
                self._status, self._acquired = "missing", False
            elif st == VJD_BUSY:
                self._status, self._acquired = "busy", False
            elif not (d.GetVJDAxisExist(dev, AXIS_X) and d.GetVJDAxisExist(dev, AXIS_Y)) \
                    or d.GetVJDButtonNumber(dev) < MIN_BUTTONS:
                self._status = "no_axes"
            elif st == VJD_OWN and self._acquired:
                self._status = "ok"
            elif d.AcquireVJD(dev):
                self._acquired = True
                d.ResetVJD(dev)
                d.SetAxis(AXIS_CENTRE, dev, AXIS_X)
                d.SetAxis(AXIS_CENTRE, dev, AXIS_Y)
                self._status = "ok"
            else:
                self._status = "busy"
        except OSError:
            log.exception("vJoy poll failed")
            self._status, self._acquired, self.buttons = "not_installed", False, None

    def _ok(self) -> bool:
        return self._status == "ok" and self._acquired

    # Output protocol ----------------------------------------------------------------------------
    def set_monitor(self, rect: tuple[int, int, int, int]) -> None:
        self._rect = tuple(rect)

    def _axis(self, p: float, origin: int, size: int) -> int:
        return min(max(round((p - origin) / max(size - 1, 1) * AXIS_MAX), 0), AXIS_MAX)

    def set_gestures(self, on: bool, threshold_pct: int, window_ms: int = WINDOW_DEFAULT_MS) -> None:
        """Swipe gestures on/off: a fast sweep of the gun taps the arrow key in its direction."""
        self._arrows.set(on, threshold_pct, window_ms)

    def set_gesture_target(self, target: str) -> None:
        """Where a gesture goes: "arrows" (arrow keys on the keyboard) or "buttons" (joystick buttons 7-10)."""
        if target in GESTURE_TARGETS and target != self.gesture_target:
            self._arrows.release()  # let go of a held arrow / button before switching
            self.gesture_target = target

    def _gesture_key(self, vk: int, down: bool) -> None:
        if self.gesture_target == "buttons":
            self.joy_button(_ARROW_BUTTONS[vk], down)
        else:
            self.key(vk, down)

    @property
    def gestures(self):
        return self._arrows.detector

    def feed_gestures(self, px: float, py: float) -> None:
        """Gestures only, the axes stay still (pause)."""
        self._arrows.feed(self._rect[2], self._rect[3], px, py)

    def move(self, px: float, py: float) -> None:
        x, y, w, h = self._rect
        self._arrows.feed(w, h, px, py)  # arrows are keys: they work even when the vJoy device is missing
        if not self._ok():
            return
        self._dll.SetAxis(self._axis(px, x, w), self.device_id, AXIS_X)
        self._dll.SetAxis(self._axis(py, y, h), self.device_id, AXIS_Y)

    def joy_button(self, n: int, down: bool) -> None:
        if not self._ok():
            return
        (self._held.add if down else self._held.discard)(n)
        self._dll.SetBtn(down, self.device_id, n)

    def offscreen_fire(self, down: bool) -> None:
        self.joy_button(RELOAD_BUTTON, down)

    def _sender(self):
        if self._send is None:
            from gaime.output_cursor import CursorOutput
            self._send = CursorOutput()
        return self._send

    def mouse(self, button: str, down: bool) -> None:
        self._sender().mouse(button, down)

    def key(self, vk: int, down: bool) -> None:
        self._sender().key(vk, down)

    def close(self) -> None:
        """Release buttons, centre the axes and give the device back (slot left without a gun, app exit)."""
        self._arrows.release()
        if not self._ok():
            return
        for n in sorted(self._held):
            self._dll.SetBtn(False, self.device_id, n)
        self._held.clear()
        self._dll.SetAxis(AXIS_CENTRE, self.device_id, AXIS_X)
        self._dll.SetAxis(AXIS_CENTRE, self.device_id, AXIS_Y)
        self._dll.RelinquishVJD(self.device_id)
        self._acquired = False
        self._status = "free"
