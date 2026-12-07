import ctypes
import ctypes.wintypes as wt
from dataclasses import dataclass

SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79
MONITORINFOF_PRIMARY = 1
EDD_GET_DEVICE_INTERFACE_NAME = 1
DISPLAY_DEVICE_ACTIVE = 1


@dataclass(frozen=True)
class Monitor:
    device: str
    x: int
    y: int
    w: int
    h: int
    primary: bool
    # The screen's own ID (its device interface path: model from the EDID + the graphics card port). Unlike
    # `device` (\\.\DISPLAYn) it does not change when Windows renumbers the displays after a restart.
    # "" when unknown (configs saved before it existed).
    uid: str = ""


def same_screen(a: Monitor, b: Monitor) -> bool:
    """The same physical screen: by uid when both have one, else by Windows' display name."""
    if a.uid and b.uid:
        return a.uid == b.uid
    return a.device == b.device


class _DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("DeviceName", wt.WCHAR * 32), ("DeviceString", wt.WCHAR * 128),
                ("StateFlags", wt.DWORD), ("DeviceID", wt.WCHAR * 128), ("DeviceKey", wt.WCHAR * 128)]


def screen_uid(device: str, user32=None) -> str:
    """Device interface path of the (first active) screen shown on display `device`, "" if Windows gives none."""
    user32 = user32 or ctypes.windll.user32
    i = 0
    while True:
        dd = _DISPLAY_DEVICEW()
        dd.cb = ctypes.sizeof(dd)
        if not user32.EnumDisplayDevicesW(device, i, ctypes.byref(dd), EDD_GET_DEVICE_INTERFACE_NAME):
            return ""
        if dd.StateFlags & DISPLAY_DEVICE_ACTIVE and dd.DeviceID:
            return dd.DeviceID.lower()
        i += 1


class _MONITORINFOEXW(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT),
                ("dwFlags", wt.DWORD), ("szDevice", wt.WCHAR * 32)]


def list_monitors() -> list[Monitor]:
    user32 = ctypes.windll.user32
    found: list[Monitor] = []
    proc_t = ctypes.WINFUNCTYPE(ctypes.c_int, wt.HMONITOR, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM)

    def cb(hmon, _hdc, _rect, _lp):
        info = _MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(info)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            r = info.rcMonitor
            found.append(Monitor(info.szDevice, r.left, r.top, r.right - r.left, r.bottom - r.top,
                                 bool(info.dwFlags & MONITORINFOF_PRIMARY), screen_uid(info.szDevice, user32)))
        return 1

    user32.EnumDisplayMonitors(None, None, proc_t(cb), 0)
    return found


def virtual_desktop() -> tuple[int, int, int, int]:
    gm = ctypes.windll.user32.GetSystemMetrics
    return (gm(SM_XVIRTUALSCREEN), gm(SM_YVIRTUALSCREEN), gm(SM_CXVIRTUALSCREEN), gm(SM_CYVIRTUALSCREEN))


def to_absolute(px: float, py: float, vdesk: tuple[int, int, int, int]) -> tuple[int, int]:
    vx, vy, vw, vh = vdesk
    ax = round((px - vx) * 65535 / max(vw - 1, 1))
    ay = round((py - vy) * 65535 / max(vh - 1, 1))
    return min(max(ax, 0), 65535), min(max(ay, 0), 65535)


DEFAULT_MONITOR = Monitor("", 0, 0, 1920, 1080, True)


def pick_screen(screens: list[tuple[int, int, int, int, float]], monitor: Monitor) -> int | None:
    """Index of the Qt screen (x, y, w, h, devicePixelRatio) showing `monitor` (physical px)."""
    for i, (x, y, w, h, dpr) in enumerate(screens):
        if (round(w * dpr), round(h * dpr)) == (monitor.w, monitor.h) and \
                (x == monitor.x or round(x * dpr) == monitor.x) and (y == monitor.y or round(y * dpr) == monitor.y):
            return i
    return None


def resolve_monitor(saved: Monitor | None, monitors: list[Monitor]) -> tuple[Monitor, bool]:
    if not monitors:  # e.g. during a display mode change
        return (saved or DEFAULT_MONITOR), False
    primary = next((m for m in monitors if m.primary), monitors[0])
    if saved is None:
        return primary, False
    same = next((m for m in monitors if same_screen(m, saved)), None)
    if same is None:
        return primary, True
    return same, (same.x, same.y, same.w, same.h) != (saved.x, saved.y, saved.w, saved.h)
