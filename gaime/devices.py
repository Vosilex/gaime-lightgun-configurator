import ctypes
import winreg
import re
from dataclasses import dataclass

import hid

from gaime.constants import PID, TOUCH_INTERFACE, VID

_COMPOSITE = re.compile(r"^USB\\VID_2E2C&PID_0631\\", re.IGNORECASE)
CR_SUCCESS = 0
MAX_DEVICE_ID_LEN = 200


@dataclass
class GunInfo:
    port_id: str
    touch_path: bytes
    touch_instance_id: str


def path_to_instance_id(path: str) -> str:
    """Device interface path (\\\\?\\HID#...#{guid}[\\suffix]) -> device instance ID."""
    p = path
    if p.startswith("\\\\?\\") or p.startswith("\\\\.\\"):
        p = p[4:]
    p = p.split("#{", 1)[0]
    return p.replace("#", "\\").upper()


def _cfgmgr():
    return ctypes.WinDLL("cfgmgr32")


def parent_port_id(instance_id: str) -> str | None:
    """Walk the device tree up to the gun's USB composite node (USB\\VID_2E2C&PID_0631\\...)."""
    cm = _cfgmgr()
    devinst = ctypes.c_uint32()
    if cm.CM_Locate_DevNodeW(ctypes.byref(devinst), ctypes.c_wchar_p(instance_id), 0) != CR_SUCCESS:
        return None
    buf = ctypes.create_unicode_buffer(MAX_DEVICE_ID_LEN)
    for _ in range(8):
        if cm.CM_Get_Device_IDW(devinst, buf, MAX_DEVICE_ID_LEN, 0) != CR_SUCCESS:
            return None
        if _COMPOSITE.match(buf.value):
            return buf.value.upper()
        parent = ctypes.c_uint32()
        if cm.CM_Get_Parent(ctypes.byref(parent), devinst, 0) != CR_SUCCESS:
            return None
        devinst = parent
    return None


def find_guns() -> list[GunInfo]:
    guns = []
    for d in hid.enumerate(VID, PID):
        if d["interface_number"] != TOUCH_INTERFACE:
            continue
        path = d["path"]
        iid = path_to_instance_id(path.decode(errors="replace"))
        port = parent_port_id(iid)
        if port:
            guns.append(GunInfo(port_id=port, touch_path=path, touch_instance_id=iid))
    return guns


CM_DRP_SERVICE = 0x05
CM_DRP_ADDRESS = 0x1D


def _child_ids(cm, devinst: int):
    child = ctypes.c_uint32()
    if cm.CM_Get_Child(ctypes.byref(child), devinst, 0) != CR_SUCCESS:
        return
    buf = ctypes.create_unicode_buffer(MAX_DEVICE_ID_LEN)
    while True:
        if cm.CM_Get_Device_IDW(child, buf, MAX_DEVICE_ID_LEN, 0) == CR_SUCCESS:
            yield child.value, buf.value.upper()
        sib = ctypes.c_uint32()
        if cm.CM_Get_Sibling(ctypes.byref(sib), child, 0) != CR_SUCCESS:
            return
        child = sib


def kbd_interface_service(port_id: str) -> str | None:
    """Driver service of the gun's keyboard interface (MI_00), e.g. 'HidUsb' or 'WinUSB'; None if absent."""
    cm = _cfgmgr()
    devinst = ctypes.c_uint32()
    if cm.CM_Locate_DevNodeW(ctypes.byref(devinst), ctypes.c_wchar_p(port_id), 0) != CR_SUCCESS:
        return None
    for dn, did in _child_ids(cm, devinst.value):
        if "&MI_00" in did:
            buf = ctypes.create_unicode_buffer(256)
            size = ctypes.c_ulong(ctypes.sizeof(buf))
            if cm.CM_Get_DevNode_Registry_PropertyW(dn, CM_DRP_SERVICE, None, buf, ctypes.byref(size), 0) \
                    != CR_SUCCESS:
                return None
            return buf.value or None
    return None


def port_address(port_id: str) -> int | None:
    """USB port number of the gun on its hub (matches libusb's last port number)."""
    cm = _cfgmgr()
    devinst = ctypes.c_uint32()
    if cm.CM_Locate_DevNodeW(ctypes.byref(devinst), ctypes.c_wchar_p(port_id), 0) != CR_SUCCESS:
        return None
    addr, size = ctypes.c_uint32(), ctypes.c_ulong(4)
    if cm.CM_Get_DevNode_Registry_PropertyW(devinst.value, CM_DRP_ADDRESS, None, ctypes.byref(addr),
                                            ctypes.byref(size), 0) != CR_SUCCESS:
        return None
    return addr.value


# The gun reports a new USB serial number on every plug-in, so Windows gives it new device IDs each time and
# HidHide's hide list stops matching. Telling Windows to ignore the serial for this VID/PID makes the IDs depend
# only on the USB port. Reading the flag needs no admin rights; setting it does (UAC).
USB_FLAGS_KEY = r"SYSTEM\CurrentControlSet\Control\UsbFlags"
SERIAL_FLAG = "IgnoreHWSerNum2E2C0631"


def serial_ignored() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, USB_FLAGS_KEY) as k:
            value, _type = winreg.QueryValueEx(k, SERIAL_FLAG)
    except OSError:
        return False
    return bytes(value[:1]) == b"\x01" if isinstance(value, (bytes, bytearray)) else bool(value)


def serial_ignore_command() -> tuple[str, str]:
    """(exe, arguments) that set the flag; run elevated."""
    import os
    exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "reg.exe")
    return exe, f'add "HKLM\{USB_FLAGS_KEY}" /v {SERIAL_FLAG} /t REG_BINARY /d 01 /f'


def run_elevated(exe: str, args: str) -> bool:
    """Start `exe args` with a UAC prompt and wait for it; True if it ran and exited with code 0."""
    import ctypes.wintypes as wt

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wt.HWND), ("lpVerb", wt.LPCWSTR),
                    ("lpFile", wt.LPCWSTR), ("lpParameters", wt.LPCWSTR), ("lpDirectory", wt.LPCWSTR),
                    ("nShow", ctypes.c_int), ("hInstApp", wt.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                    ("lpClass", wt.LPCWSTR), ("hkeyClass", wt.HKEY), ("dwHotKey", wt.DWORD),
                    ("hIconOrMonitor", wt.HANDLE), ("hProcess", wt.HANDLE)]

    SEE_MASK_NOCLOSEPROCESS, SW_HIDE = 0x40, 0
    info = SHELLEXECUTEINFOW(cbSize=ctypes.sizeof(SHELLEXECUTEINFOW), fMask=SEE_MASK_NOCLOSEPROCESS,
                             lpVerb="runas", lpFile=exe, lpParameters=args, nShow=SW_HIDE)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
    shell32.ShellExecuteExW.restype = wt.BOOL
    if not shell32.ShellExecuteExW(ctypes.byref(info)) or not info.hProcess:
        return False  # UAC declined or failed
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
    k32.GetExitCodeProcess.argtypes = [wt.HANDLE, ctypes.POINTER(wt.DWORD)]
    k32.CloseHandle.argtypes = [wt.HANDLE]
    k32.WaitForSingleObject(info.hProcess, 15000)
    code = wt.DWORD(1)
    k32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
    k32.CloseHandle(info.hProcess)
    return code.value == 0
