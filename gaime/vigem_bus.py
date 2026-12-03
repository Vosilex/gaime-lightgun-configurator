"""Is the ViGEmBus driver present? Asked through SetupAPI (the device interface list), without opening the bus.

vgamepad connects to the bus once, at import, and keeps that connection for the life of the process. If the
driver is uninstalled meanwhile, any call through the old connection reaches a removed driver and can crash
Windows (blue screen). So presence is checked here, read-only, before vgamepad is imported or used.
"""
import ctypes
import logging
import sys
import uuid

log = logging.getLogger(__name__)

GUID_DEVINTERFACE_VIGEM = "96E42B22-F5E9-42F8-B043-ED0F932F014F"  # ViGEmBus Common.h
_DIGCF_PRESENT, _DIGCF_DEVICEINTERFACE = 0x02, 0x10


def bus_paths() -> frozenset[str]:
    """Device paths of the ViGEm buses present now (empty when the driver is missing or on error)."""
    if sys.platform != "win32":
        return frozenset()
    try:
        return frozenset(_enum_paths())
    except Exception:  # noqa: BLE001 - treat any SetupAPI failure as "no bus": the safe answer
        log.warning("ViGEmBus presence check failed", exc_info=True)
        return frozenset()


def _enum_paths() -> list[str]:
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8)]

    class IFDATA(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("InterfaceClassGuid", GUID), ("Flags", wintypes.DWORD),
                    ("Reserved", ctypes.c_size_t)]

    class DETAIL(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("DevicePath", wintypes.WCHAR * 1024)]

    api = ctypes.WinDLL("setupapi", use_last_error=True)
    api.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    api.SetupDiGetClassDevsW.argtypes = (ctypes.POINTER(GUID), wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD)
    api.SetupDiEnumDeviceInterfaces.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(GUID),
                                                wintypes.DWORD, ctypes.POINTER(IFDATA))
    api.SetupDiGetDeviceInterfaceDetailW.argtypes = (ctypes.c_void_p, ctypes.POINTER(IFDATA), ctypes.c_void_p,
                                                     wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p)
    api.SetupDiDestroyDeviceInfoList.argtypes = (ctypes.c_void_p,)

    u = uuid.UUID(GUID_DEVINTERFACE_VIGEM)
    g = GUID(u.fields[0], u.fields[1], u.fields[2], (ctypes.c_ubyte * 8)(*u.bytes[8:]))
    h = api.SetupDiGetClassDevsW(ctypes.byref(g), None, None, _DIGCF_PRESENT | _DIGCF_DEVICEINTERFACE)
    if not h or h == ctypes.c_void_p(-1).value:
        raise OSError(ctypes.get_last_error(), "SetupDiGetClassDevsW failed")
    paths = []
    try:
        data = IFDATA(cbSize=ctypes.sizeof(IFDATA))
        i = 0
        while api.SetupDiEnumDeviceInterfaces(h, None, ctypes.byref(g), i, ctypes.byref(data)):
            detail = DETAIL(cbSize=8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6)
            if api.SetupDiGetDeviceInterfaceDetailW(h, ctypes.byref(data), ctypes.byref(detail), ctypes.sizeof(detail),
                                                    None, None):
                paths.append(detail.DevicePath.lower())
            i += 1
    finally:
        api.SetupDiDestroyDeviceInfoList(h)
    return paths
