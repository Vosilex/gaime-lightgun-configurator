"""Raw Input listener that reports key presses coming from the gun's keyboard interface only."""
import ctypes
import ctypes.wintypes as wt
import threading
from typing import Callable

from gaime.constants import GUN_KEYS
from gaime.devices import parent_port_id, path_to_instance_id

WM_INPUT = 0x00FF
WM_QUIT = 0x0012
RIDEV_INPUTSINK = 0x00000100
RID_INPUT = 0x10000003
RIDI_DEVICENAME = 0x20000007
RIM_TYPEKEYBOARD = 1
RI_KEY_BREAK = 1
HWND_MESSAGE = wt.HWND(-3)
TAG = "VID_2E2C&PID_0631"

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", wt.USHORT), ("usUsage", wt.USHORT), ("dwFlags", wt.DWORD), ("hwndTarget", wt.HWND)]


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", wt.DWORD), ("dwSize", wt.DWORD), ("hDevice", wt.HANDLE), ("wParam", wt.WPARAM)]


class RAWKEYBOARD(ctypes.Structure):
    _fields_ = [("MakeCode", wt.USHORT), ("Flags", wt.USHORT), ("Reserved", wt.USHORT),
                ("VKey", wt.USHORT), ("Message", wt.UINT), ("ExtraInformation", wt.ULONG)]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]


class GunKeyListener:
    def __init__(self, on_key: Callable[[str, str, bool], None]):
        self._on_key = on_key
        self._ports: dict[int, str | None] = {}
        self._thread = threading.Thread(target=self._run, daemon=True, name="GunKeyListener")
        self._thread_id = None
        self._wndproc = WNDPROC(self._proc)
        u = ctypes.WinDLL("user32", use_last_error=True)
        u.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        u.DefWindowProcW.restype = LRESULT
        u.GetRawInputData.argtypes = [wt.HANDLE, wt.UINT, ctypes.c_void_p, ctypes.POINTER(wt.UINT), wt.UINT]
        u.GetRawInputDeviceInfoW.argtypes = [wt.HANDLE, wt.UINT, ctypes.c_void_p, ctypes.POINTER(wt.UINT)]
        u.CreateWindowExW.restype = wt.HWND
        u.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                      ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
        # Full prototypes: without them ctypes truncates 64-bit handles/pointers to int (access violations).
        u.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
        u.RegisterClassW.restype = wt.ATOM
        u.RegisterRawInputDevices.argtypes = [ctypes.POINTER(RAWINPUTDEVICE), wt.UINT, wt.UINT]
        u.RegisterRawInputDevices.restype = wt.BOOL
        u.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
        u.GetMessageW.restype = wt.BOOL
        u.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
        u.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
        u.DispatchMessageW.restype = LRESULT
        u.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.GetModuleHandleW.argtypes = [wt.LPCWSTR]
        k.GetModuleHandleW.restype = wt.HMODULE
        self._u, self._k = u, k

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        if self._thread_id:
            self._u.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)

    def _port_for(self, handle: int) -> str | None:
        if handle not in self._ports:
            n = wt.UINT(0)
            self._u.GetRawInputDeviceInfoW(handle, RIDI_DEVICENAME, None, ctypes.byref(n))
            buf = ctypes.create_unicode_buffer(n.value + 1)
            self._u.GetRawInputDeviceInfoW(handle, RIDI_DEVICENAME, buf, ctypes.byref(n))
            name = buf.value
            self._ports[handle] = parent_port_id(path_to_instance_id(name)) if TAG in name.upper() else None
        return self._ports[handle]

    def _proc(self, hwnd, msg, wparam, lparam):
        if msg == WM_INPUT:
            try:
                self._handle(lparam)
            except Exception:  # never let an exception escape into the window procedure
                pass
        return self._u.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _handle(self, lparam) -> None:
        hdr_size = ctypes.sizeof(RAWINPUTHEADER)
        size = wt.UINT(0)
        self._u.GetRawInputData(lparam, RID_INPUT, None, ctypes.byref(size), hdr_size)
        buf = ctypes.create_string_buffer(size.value)
        self._u.GetRawInputData(lparam, RID_INPUT, buf, ctypes.byref(size), hdr_size)
        hdr = RAWINPUTHEADER.from_buffer_copy(buf)
        if hdr.dwType != RIM_TYPEKEYBOARD:
            return
        kb = RAWKEYBOARD.from_buffer_copy(buf, hdr_size)
        button = GUN_KEYS.get(kb.VKey)
        if button is None:
            return
        port = self._port_for(hdr.hDevice or 0)
        if port:
            self._on_key(port, button, not (kb.Flags & RI_KEY_BREAK))

    def _run(self) -> None:
        self._thread_id = self._k.GetCurrentThreadId()
        hinst = self._k.GetModuleHandleW(None)
        wc = WNDCLASSW(lpfnWndProc=self._wndproc, hInstance=hinst, lpszClassName="GaimeKeyListener")
        self._u.RegisterClassW(ctypes.byref(wc))
        hwnd = self._u.CreateWindowExW(0, "GaimeKeyListener", "GaimeKeyListener", 0, 0, 0, 0, 0,
                                       HWND_MESSAGE, None, hinst, None)
        dev = RAWINPUTDEVICE(0x01, 0x06, RIDEV_INPUTSINK, hwnd)
        self._u.RegisterRawInputDevices(ctypes.byref(dev), 1, ctypes.sizeof(RAWINPUTDEVICE))
        msg = wt.MSG()
        while self._u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            self._u.TranslateMessage(ctypes.byref(msg))
            self._u.DispatchMessageW(ctypes.byref(msg))


MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x0002, 0x0004, 0x4000
WM_HOTKEY = 0x0312
VK_Q = 0x51


class GlobalHotkey:
    """System-wide hotkey (default Ctrl+Shift+Q) delivered on its own message-loop thread."""

    def __init__(self, on_press: Callable[[], None], modifiers: int = MOD_CONTROL | MOD_SHIFT, vk: int = VK_Q):
        self._on_press, self._mods, self._vk = on_press, modifiers | MOD_NOREPEAT, vk
        self.registered: bool | None = None  # None until the thread has tried
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True, name="GlobalHotkey")
        self._thread_id = None
        u = ctypes.WinDLL("user32", use_last_error=True)
        u.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
        u.RegisterHotKey.restype = wt.BOOL
        u.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
        u.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
        u.GetMessageW.restype = wt.BOOL
        u.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
        self._u = u

    def start(self, timeout: float = 2.0) -> bool:
        self._thread.start()
        self._ready.wait(timeout)
        return bool(self.registered)

    def stop(self) -> None:
        if self._thread_id:
            self._u.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread.is_alive():
            self._thread.join(1.0)  # make sure the combination is unregistered before re-registering

    def _run(self) -> None:
        self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        self.registered = bool(self._u.RegisterHotKey(None, 1, self._mods, self._vk))
        self._ready.set()
        if not self.registered:
            return
        msg = wt.MSG()
        try:
            while self._u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    try:
                        self._on_press()
                    except Exception:
                        pass
        finally:
            self._u.UnregisterHotKey(None, 1)
