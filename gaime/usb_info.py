"""Read-only information about the gun's camera.

Sources, none of which change anything on the gun:
- Windows' own device records (driver, hardware IDs, location) and the hub's connection state (USB speed);
- standard GET_DESCRIPTOR requests through the hub driver, the same ones Windows sends when the gun is plugged in.
"""
import ctypes
import ctypes.wintypes as wt
import struct
import uuid
from dataclasses import dataclass, field

# --- descriptor parsing (pure) -------------------------------------------------------------------
CT_CONTROLS = ["Scanning Mode", "Auto-Exposure Mode", "Auto-Exposure Priority", "Exposure Time (Absolute)",
               "Exposure Time (Relative)", "Focus (Absolute)", "Focus (Relative)", "Iris (Absolute)",
               "Iris (Relative)", "Zoom (Absolute)", "Zoom (Relative)", "PanTilt (Absolute)", "PanTilt (Relative)",
               "Roll (Absolute)", "Roll (Relative)", None, None, "Focus Auto", "Privacy"]
PU_CONTROLS = ["Brightness", "Contrast", "Hue", "Saturation", "Sharpness", "Gamma", "White Balance Temperature",
               "White Balance Component", "Backlight Compensation", "Gain", "Power Line Frequency", "Hue Auto",
               "White Balance Temperature Auto", "White Balance Component Auto", "Digital Multiplier",
               "Digital Multiplier Limit", "Analog Video Standard", "Analog Video Lock Status", "Contrast Auto"]
TERMINAL_TYPES = {0x0101: "USB streaming", 0x0201: "camera sensor", 0x0202: "media transport input"}
FORMAT_GUIDS = {"32595559-0000-0010-8000-00aa00389b71": "YUY2", "3231564e-0000-0010-8000-00aa00389b71": "NV12"}
SPEEDS = {0: "Low Speed (1.5 Mb/s)", 1: "Full Speed (12 Mb/s)", 2: "High Speed (480 Mb/s)",
          3: "SuperSpeed (5 Gb/s)", 4: "SuperSpeed+ (10 Gb/s)"}


def _bits(data: bytes) -> list[int]:
    return [b for b in range(len(data) * 8) if data[b // 8] >> (b % 8) & 1]


def _names(bits: list[int], table: list) -> list[str]:
    return [(table[b] if b < len(table) and table[b] else f"bit {b}") for b in bits]


@dataclass
class Frame:
    index: int
    width: int
    height: int
    fps: list[float]
    max_frame_bytes: int
    max_bitrate: int


@dataclass
class VideoFormat:
    index: int
    name: str
    bits_per_pixel: int | None
    frames: list[Frame] = field(default_factory=list)


@dataclass
class Extension:
    unit: int
    guid: str
    controls: int
    enabled: list[int]
    name_index: int


@dataclass
class CameraDescriptors:
    usb_version: str = ""
    vid: int = 0
    pid: int = 0
    device_version: str = ""
    strings: dict[str, int] = field(default_factory=dict)  # manufacturer/product/serial -> string index
    max_power_ma: int = 0
    uvc_version: str = ""
    clock_hz: int = 0
    interface_name_index: int = 0
    terminal_type: int = 0
    camera_controls: list[str] = field(default_factory=list)
    processing_controls: list[str] = field(default_factory=list)
    extensions: list[Extension] = field(default_factory=list)
    output_terminal_type: int = 0
    formats: list[VideoFormat] = field(default_factory=list)
    color: tuple[int, int, int] | None = None
    bandwidths: list[tuple[int, int, int]] = field(default_factory=list)  # (alt, bytes per microframe, name idx)
    interrupt_endpoint: tuple[int, int] | None = None  # (address, max packet)


def _bcd(v: int) -> str:
    return f"{v >> 8:x}.{v & 0xFF:02x}"


def _fps(interval: int) -> float:
    return round(1e7 / interval, 2) if interval else 0.0


def parse(device: bytes, config: bytes) -> CameraDescriptors:
    """Pick out the camera (UVC) part of the gun's device and configuration descriptors."""
    d = CameraDescriptors()
    if len(device) >= 18:
        bcd_usb, = struct.unpack_from("<H", device, 2)
        d.vid, d.pid, bcd_dev = struct.unpack_from("<HHH", device, 8)
        d.usb_version, d.device_version = _bcd(bcd_usb), _bcd(bcd_dev)
        d.strings = {"manufacturer": device[14], "product": device[15], "serial": device[16]}
    if len(config) >= 9:
        d.max_power_ma = config[8] * 2
    i, iface, alt = 0, None, 0
    while i + 2 <= len(config):
        ln, typ = config[i], config[i + 1]
        if ln == 0:
            break
        x = config[i:i + ln]
        if typ == 4:  # interface
            iface, alt = (x[5], x[6]), x[3]
            if iface == (0x0E, 0x01):
                d.interface_name_index = x[8]
            bw_name = x[8]
        elif typ == 5 and iface == (0x0E, 0x01):
            d.interrupt_endpoint = (x[2], struct.unpack_from("<H", x, 4)[0])
        elif typ == 5 and iface == (0x0E, 0x02):
            mp = struct.unpack_from("<H", x, 4)[0]
            d.bandwidths.append((alt, (mp & 0x7FF) * (((mp >> 11) & 3) + 1), bw_name))
        elif typ == 0x24 and iface == (0x0E, 0x01):
            _parse_vc(d, x)
        elif typ == 0x24 and iface == (0x0E, 0x02):
            _parse_vs(d, x)
        i += ln
    return d


def _parse_vc(d: CameraDescriptors, x: bytes) -> None:
    sub = x[2]
    if sub == 1:
        d.uvc_version = _bcd(struct.unpack_from("<H", x, 3)[0])
        d.clock_hz = struct.unpack_from("<I", x, 7)[0]
    elif sub == 2:
        d.terminal_type = struct.unpack_from("<H", x, 4)[0]
        if d.terminal_type == 0x0201 and len(x) >= 15:
            d.camera_controls = _names(_bits(x[15:15 + x[14]]), CT_CONTROLS)
    elif sub == 3:
        d.output_terminal_type = struct.unpack_from("<H", x, 4)[0]
    elif sub == 5:
        d.processing_controls = _names(_bits(x[8:8 + x[7]]), PU_CONTROLS)
    elif sub == 6:
        npins = x[21]
        csize = x[22 + npins]
        d.extensions.append(Extension(x[3], str(uuid.UUID(bytes_le=bytes(x[4:20]))), x[20],
                                      _bits(x[23 + npins:23 + npins + csize]), x[23 + npins + csize]))


def _parse_vs(d: CameraDescriptors, x: bytes) -> None:
    sub = x[2]
    if sub in (4, 16):  # uncompressed / frame-based format
        g = str(uuid.UUID(bytes_le=bytes(x[5:21])))
        d.formats.append(VideoFormat(x[3], FORMAT_GUIDS.get(g, g), x[21]))
    elif sub == 6:
        d.formats.append(VideoFormat(x[3], "MJPEG", None))
    elif sub in (5, 7) and d.formats:
        w, h = struct.unpack_from("<HH", x, 5)
        max_bitrate, = struct.unpack_from("<I", x, 13)
        buf, = struct.unpack_from("<I", x, 17)
        kind = x[25]
        vals = [struct.unpack_from("<I", x, 26 + 4 * k)[0] for k in range(kind or 3) if 26 + 4 * k + 4 <= len(x)]
        fps = [_fps(v) for v in vals] if kind else [_fps(vals[1]), _fps(vals[0])]  # continuous: min..max
        d.formats[-1].frames.append(Frame(x[3], w, h, fps, buf, max_bitrate))
    elif sub == 13:
        d.color = (x[3], x[4], x[5])


# --- Windows access --------------------------------------------------------------------------------
GUID_DEVINTERFACE_USB_HUB = uuid.UUID("f18a0e88-c30c-11d0-8815-00a0c906bed8")
IOCTL_GET_DESCRIPTOR = 0x220410
IOCTL_GET_NODE_CONNECTION_INFORMATION_EX = 0x220448
CM_DRP = {"hardware_ids": 0x02, "service": 0x05, "manufacturer": 0x0C, "location": 0x0E}
DEVPKEY_DRIVER = "a8b865dd-2e3d-4094-ad97-e593a70c75d6"  # 2 date, 3 version, 4 description, 9 provider
CR_SUCCESS = 0


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD), ("Data4", ctypes.c_ubyte * 8)]


class _DEVPROPKEY(ctypes.Structure):
    _fields_ = [("fmtid", _GUID), ("pid", wt.ULONG)]


def _guid(u: uuid.UUID) -> _GUID:
    g = _GUID()
    ctypes.memmove(ctypes.byref(g), u.bytes_le, 16)
    return g


def _apis():
    cm = ctypes.WinDLL("cfgmgr32")
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wt.HANDLE
    k32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD, wt.DWORD, wt.HANDLE]
    k32.DeviceIoControl.argtypes = [wt.HANDLE, wt.DWORD, wt.LPVOID, wt.DWORD, wt.LPVOID, wt.DWORD,
                                    ctypes.POINTER(wt.DWORD), wt.LPVOID]
    k32.CloseHandle.argtypes = [wt.HANDLE]
    return cm, k32


def _devnode(cm, instance_id: str) -> int | None:
    dn = ctypes.c_uint32()
    return dn.value if cm.CM_Locate_DevNodeW(ctypes.byref(dn), ctypes.c_wchar_p(instance_id), 0) == CR_SUCCESS \
        else None


def _registry_prop(cm, dn: int, prop: int) -> list[str]:
    size = ctypes.c_ulong(0)
    cm.CM_Get_DevNode_Registry_PropertyW(dn, prop, None, None, ctypes.byref(size), 0)
    if not size.value:
        return []
    buf = ctypes.create_unicode_buffer(size.value // 2 + 1)
    if cm.CM_Get_DevNode_Registry_PropertyW(dn, prop, None, buf, ctypes.byref(size), 0) != CR_SUCCESS:
        return []
    return [s for s in ctypes.wstring_at(buf, size.value // 2).split("\0") if s]


def _driver_prop(cm, dn: int, pid: int) -> str:
    key = _DEVPROPKEY(_guid(uuid.UUID(DEVPKEY_DRIVER)), pid)
    ptype, size = ctypes.c_ulong(), ctypes.c_ulong(0)
    cm.CM_Get_DevNode_PropertyW(dn, ctypes.byref(key), ctypes.byref(ptype), None, ctypes.byref(size), 0)
    if not size.value:
        return ""
    buf = ctypes.create_string_buffer(size.value)
    if cm.CM_Get_DevNode_PropertyW(dn, ctypes.byref(key), ctypes.byref(ptype), buf, ctypes.byref(size), 0):
        return ""
    if ptype.value == 0x10:  # FILETIME
        ft, = struct.unpack_from("<Q", buf.raw)
        import datetime
        return (datetime.datetime(1601, 1, 1) + datetime.timedelta(microseconds=ft // 10)).date().isoformat()
    return buf.raw.decode("utf-16-le", "replace").rstrip("\0")


def windows_info(camera_instance_id: str) -> dict[str, str]:
    """What Windows knows about the camera interface (no USB traffic)."""
    cm, _ = _apis()
    dn = _devnode(cm, camera_instance_id)
    if dn is None:
        return {}
    info = {"instance_id": camera_instance_id}
    for name, prop in CM_DRP.items():
        vals = _registry_prop(cm, dn, prop)
        if vals:
            info[name] = ", ".join(vals)
    for name, pid in (("driver", 4), ("driver_provider", 9), ("driver_version", 3), ("driver_date", 2)):
        v = _driver_prop(cm, dn, pid)
        if v:
            info[name] = v
    return info


def _hub_and_port(cm, port_id: str) -> tuple[str, int] | None:
    dn = _devnode(cm, port_id)
    if dn is None:
        return None
    addr, size = ctypes.c_uint32(), ctypes.c_ulong(4)
    if cm.CM_Get_DevNode_Registry_PropertyW(dn, 0x1D, None, ctypes.byref(addr), ctypes.byref(size), 0):
        return None
    parent = ctypes.c_uint32()
    cm.CM_Get_Parent(ctypes.byref(parent), dn, 0)
    hub_id = ctypes.create_unicode_buffer(200)
    cm.CM_Get_Device_IDW(parent.value, hub_id, 200, 0)
    g = _guid(GUID_DEVINTERFACE_USB_HUB)
    n = ctypes.c_ulong()
    cm.CM_Get_Device_Interface_List_SizeW(ctypes.byref(n), ctypes.byref(g), hub_id, 0)
    if n.value <= 1:
        return None
    buf = ctypes.create_unicode_buffer(n.value)
    cm.CM_Get_Device_Interface_ListW(ctypes.byref(g), hub_id, buf, n.value, 0)
    return buf.value, addr.value


@dataclass
class UsbRead:
    device: bytes = b""
    config: bytes = b""
    strings: dict[int, str] = field(default_factory=dict)
    speed: int | None = None
    error: str = ""


def read_usb(port_id: str) -> UsbRead:
    """Device + configuration descriptors and strings (standard requests), and the link speed."""
    cm, k32 = _apis()
    out = UsbRead()
    hp = _hub_and_port(cm, port_id)
    if hp is None:
        out.error = "hub not found"
        return out
    hub_path, port = hp
    hub = k32.CreateFileW(hub_path, 0x40000000, 0x2, None, 3, 0, None)  # GENERIC_WRITE, SHARE_WRITE, OPEN_EXISTING
    if hub in (None, wt.HANDLE(-1).value):
        out.error = f"cannot open hub ({ctypes.get_last_error()})"
        return out

    def ioctl(code: int, data: bytes) -> bytes | None:
        buf = ctypes.create_string_buffer(data, len(data))
        got = wt.DWORD()
        ok = k32.DeviceIoControl(hub, code, buf, len(data), buf, len(data), ctypes.byref(got), None)
        return buf.raw[:got.value] if ok else None

    def descriptor(dtype: int, index: int, lang: int, length: int) -> bytes | None:
        r = ioctl(IOCTL_GET_DESCRIPTOR,
                  struct.pack("<IBBHHH", port, 0x80, 6, (dtype << 8) | index, lang, length) + bytes(length))
        return r[12:] if r else None

    try:
        info = ioctl(IOCTL_GET_NODE_CONNECTION_INFORMATION_EX, struct.pack("<I", port) + bytes(31 + 64))
        if info and len(info) > 23:
            out.speed = info[23]
        out.device = descriptor(1, 0, 0, 18) or b""
        head = descriptor(2, 0, 0, 9)
        if head and len(head) >= 4:
            out.config = descriptor(2, 0, 0, struct.unpack_from("<H", head, 2)[0]) or b""
        indexes = set(out.device[14:17]) if len(out.device) >= 18 else set()
        d = parse(out.device, out.config)
        indexes |= {d.interface_name_index, *(e.name_index for e in d.extensions), *(b[2] for b in d.bandwidths)}
        for idx in sorted(indexes - {0}):
            s = descriptor(3, idx, 0x0409, 255)
            if s and len(s) >= 2:
                out.strings[idx] = s[2:s[0]].decode("utf-16-le", "replace")
        if not out.config:
            out.error = "descriptors unavailable"
    finally:
        k32.CloseHandle(hub)
    return out
