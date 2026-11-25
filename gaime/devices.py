import ctypes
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
