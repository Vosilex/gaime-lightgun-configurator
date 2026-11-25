"""Read-only dump of the gun's USB descriptors (device, configuration, strings).

Only standard GET_DESCRIPTOR requests are sent, through the hub driver — exactly what Windows
does when the device is plugged in. Nothing is written to the gun.

Usage: .venv\\Scripts\\python tools\\usb_descriptors.py
"""
import ctypes
import ctypes.wintypes as wt
import struct
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gaime.devices import find_guns  # noqa: E402

cm = ctypes.WinDLL("cfgmgr32")
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateFileW.restype = wt.HANDLE
k32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD, wt.DWORD, wt.HANDLE]
k32.DeviceIoControl.argtypes = [wt.HANDLE, wt.DWORD, wt.LPVOID, wt.DWORD, wt.LPVOID, wt.DWORD,
                                ctypes.POINTER(wt.DWORD), wt.LPVOID]
k32.CloseHandle.argtypes = [wt.HANDLE]

GUID_DEVINTERFACE_USB_HUB = uuid.UUID("f18a0e88-c30c-11d0-8815-00a0c906bed8")
CM_DRP_ADDRESS = 0x1D
IOCTL_USB_GET_DESCRIPTOR_FROM_NODE_CONNECTION = 0x220410
GENERIC_WRITE, FILE_SHARE_WRITE, OPEN_EXISTING = 0x40000000, 0x2, 3
INVALID_HANDLE = wt.HANDLE(-1).value


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD), ("Data4", ctypes.c_ubyte * 8)]


def guid(u: uuid.UUID) -> GUID:
    b = u.bytes_le
    g = GUID()
    ctypes.memmove(ctypes.byref(g), b, 16)
    return g


def devnode(instance_id: str) -> int:
    d = ctypes.c_uint32()
    if cm.CM_Locate_DevNodeW(ctypes.byref(d), ctypes.c_wchar_p(instance_id), 0):
        raise RuntimeError(f"devnode not found: {instance_id}")
    return d.value


def device_id(dn: int) -> str:
    buf = ctypes.create_unicode_buffer(200)
    cm.CM_Get_Device_IDW(dn, buf, 200, 0)
    return buf.value


def hub_and_port(gun_instance: str) -> tuple[str, int]:
    dn = devnode(gun_instance)
    addr, size = ctypes.c_uint32(), ctypes.c_ulong(4)
    cm.CM_Get_DevNode_Registry_PropertyW(dn, CM_DRP_ADDRESS, None, ctypes.byref(addr), ctypes.byref(size), 0)
    parent = ctypes.c_uint32()
    cm.CM_Get_Parent(ctypes.byref(parent), dn, 0)
    hub_id = device_id(parent.value)
    g = guid(GUID_DEVINTERFACE_USB_HUB)
    n = ctypes.c_ulong()
    cm.CM_Get_Device_Interface_List_SizeW(ctypes.byref(n), ctypes.byref(g), ctypes.c_wchar_p(hub_id), 0)
    buf = ctypes.create_unicode_buffer(n.value)
    cm.CM_Get_Device_Interface_ListW(ctypes.byref(g), ctypes.c_wchar_p(hub_id), buf, n.value, 0)
    return buf.value, addr.value


def get_descriptor(hub: int, port: int, dtype: int, index: int, lang: int, length: int) -> bytes:
    # USB_DESCRIPTOR_REQUEST: ULONG ConnectionIndex; SETUP {bmRequest,bRequest,wValue,wIndex,wLength}; Data[]
    req = struct.pack("<IBBHHH", port, 0x80, 6, (dtype << 8) | index, lang, length) + bytes(length)
    buf = ctypes.create_string_buffer(req, len(req))
    out = wt.DWORD()
    if not k32.DeviceIoControl(hub, IOCTL_USB_GET_DESCRIPTOR_FROM_NODE_CONNECTION, buf, len(req),
                               buf, len(req), ctypes.byref(out), None):
        raise OSError(ctypes.get_last_error(), "GET_DESCRIPTOR failed")
    return buf.raw[12:out.value]


def string(hub, port, idx) -> str:
    if not idx:
        return ""
    try:
        d = get_descriptor(hub, port, 3, idx, 0x0409, 255)
        return d[2:d[0]].decode("utf-16-le", "replace")
    except OSError:
        return "?"


VC_SUBTYPES = {1: "VC_HEADER", 2: "INPUT_TERMINAL", 3: "OUTPUT_TERMINAL", 4: "SELECTOR_UNIT",
               5: "PROCESSING_UNIT", 6: "EXTENSION_UNIT", 7: "ENCODING_UNIT"}


def dump_config(cfg: bytes, hub, port) -> None:
    i, cur_class = 0, None
    while i + 2 <= len(cfg):
        ln, typ = cfg[i], cfg[i + 1]
        d = cfg[i:i + ln]
        if ln == 0:
            break
        if typ == 4:  # interface
            num, alt, neps, cls, sub, proto, istr = d[2], d[3], d[4], d[5], d[6], d[7], d[8]
            cur_class = (cls, sub)
            print(f"\nINTERFACE {num} alt {alt}: class 0x{cls:02X} sub 0x{sub:02X} proto 0x{proto:02X} "
                  f"endpoints {neps} '{string(hub, port, istr)}'")
        elif typ == 5:
            print(f"  ENDPOINT 0x{d[2]:02X} attr 0x{d[3]:02X} maxpacket {struct.unpack_from('<H', d, 4)[0]} "
                  f"interval {d[6]}")
        elif typ == 0x21:
            print(f"  HID descriptor: bcdHID {d[3]:02X}{d[2]:02X} report-descriptor length "
                  f"{struct.unpack_from('<H', d, 7)[0]}")
        elif typ == 0x24 and cur_class == (0x0E, 0x01):  # UVC VideoControl class-specific
            sub = d[2]
            name = VC_SUBTYPES.get(sub, f"subtype {sub}")
            if sub == 6:
                g = uuid.UUID(bytes_le=bytes(d[4:20]))
                nctl, npins = d[20], d[21]
                csize = d[22 + npins]
                bm = d[23 + npins:23 + npins + csize]
                bits = [b for b in range(csize * 8) if bm[b // 8] >> (b % 8) & 1]
                print(f"  {name}: unit {d[3]} GUID {g} controls {nctl} enabled-bits {bits} "
                      f"'{string(hub, port, d[23 + npins + csize])}'")
            elif sub == 5:
                csize = d[7]
                bm = int.from_bytes(d[8:8 + csize], "little")
                print(f"  {name}: unit {d[3]} bmControls 0x{bm:X}")
            elif sub == 2:
                print(f"  {name}: terminal {d[3]} type 0x{struct.unpack_from('<H', d, 4)[0]:04X}")
            else:
                print(f"  {name}: {d.hex(' ')}")
        elif typ == 0x24:
            print(f"  class-specific (0x24) subtype {d[2]}: {len(d)} bytes")
        elif typ == 0x0B:
            print(f"\nINTERFACE ASSOCIATION: first {d[2]} count {d[3]} class 0x{d[4]:02X} sub 0x{d[5]:02X}")
        i += ln


def main() -> None:
    guns = find_guns()
    if not guns:
        print("Gun not found")
        return
    hub_path, port = hub_and_port(guns[0].port_id)
    print(f"gun {guns[0].port_id}\nhub {hub_path}\nport {port}")
    hub = k32.CreateFileW(hub_path, GENERIC_WRITE, FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None)
    if hub in (None, INVALID_HANDLE):
        print("cannot open hub", ctypes.get_last_error())
        return
    try:
        dev = get_descriptor(hub, port, 1, 0, 0, 18)
        vid, pid, bcd = struct.unpack_from("<HHH", dev, 8)
        print(f"\nDEVICE: USB {dev[3]:02X}{dev[2]:02X} class 0x{dev[4]:02X} VID {vid:04X} PID {pid:04X} "
              f"bcdDevice {bcd:04X}")
        print(f"  manufacturer '{string(hub, port, dev[14])}' product '{string(hub, port, dev[15])}' "
              f"serial '{string(hub, port, dev[16])}'")
        head = get_descriptor(hub, port, 2, 0, 0, 9)
        total = struct.unpack_from("<H", head, 2)[0]
        cfg = get_descriptor(hub, port, 2, 0, 0, total)
        print(f"CONFIGURATION: {len(cfg)} bytes, {cfg[4]} interfaces, max power {cfg[8] * 2} mA")
        dump_config(cfg, hub, port)
    finally:
        k32.CloseHandle(hub)


if __name__ == "__main__":
    main()
