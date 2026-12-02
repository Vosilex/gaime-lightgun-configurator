"""Read-only view of the gun's UVC camera. Nothing is ever sent to the gun.

The stream is YUY2, but the gun puts the same grey value into every byte, so each frame is shown
as a raw greyscale image of (2*width) x height. By default the gun streams a scrolling test pattern.
"""
import numpy as np

CAMERA_NAME = "dashine"


def is_gun_camera(description: str) -> bool:
    return CAMERA_NAME in description.lower()


def yuyv_to_gray(data: bytes, width: int, height: int, stride: int) -> np.ndarray:
    buf = np.frombuffer(data, dtype=np.uint8, count=stride * height).reshape(height, stride)
    return np.ascontiguousarray(buf[:, : width * 2])


def gun_cameras(devices, resolve_port) -> list[tuple[str | None, object]]:
    """[(USB port of the gun, camera device)] for every gun camera; resolve_port(instance_id) -> port or None."""
    from gaime.devices import path_to_instance_id
    out = []
    for dev in devices:
        if not is_gun_camera(dev.description()):
            continue
        raw = bytes(dev.id()).decode(errors="replace")
        out.append((resolve_port(path_to_instance_id(raw)), dev))
    return out


def camera_label(port: str | None, slot: int | None) -> str:
    """'Port USB 3 — Pistolet 2' (port number = last '&' field of the gun's composite device ID)."""
    from gaime.i18n import t
    if port is None:
        return t("cam.unknown_port")
    label = t("cam.port", n=port.rsplit("&", 1)[-1])
    return label if slot is None else f"{label} — {t('tab.gun_n', n=slot + 1)}"


DEFAULT_RESOLUTION = (640, 360)  # the largest format that still streams at 30 fps


def _yuyv(formats):
    from PySide6.QtMultimedia import QVideoFrameFormat
    return [f for f in formats if f.pixelFormat() == QVideoFrameFormat.Format_YUYV]


def resolution_choices(formats) -> list[tuple[tuple[int, int], float]]:
    """[((w, h), best fps)] of the camera's YUYV formats, smallest first."""
    best: dict[tuple[int, int], float] = {}
    for f in _yuyv(formats):
        res = (f.resolution().width(), f.resolution().height())
        best[res] = max(best.get(res, 0), f.maxFrameRate())
    return sorted(best.items(), key=lambda item: item[0][0] * item[0][1])


def pick_format(formats, resolution: tuple[int, int]):
    """The fastest YUYV format of `resolution`, else of the default one; None if neither exists."""
    for res in (tuple(resolution), DEFAULT_RESOLUTION):
        match = [f for f in _yuyv(formats) if (f.resolution().width(), f.resolution().height()) == res]
        if match:
            return max(match, key=lambda f: f.maxFrameRate())
    return None


def resolution_label(res: tuple[int, int], fps: float) -> str:
    from gaime.i18n import t
    return t("cam.resolution_item", w=res[0], h=res[1], fps=f"{fps:g}")


COLOR_PRIMARIES = {1: "BT.709 / sRGB", 2: "BT.470-2 M", 3: "BT.470-2 B,G", 4: "SMPTE 170M", 5: "SMPTE 240M"}
TRANSFER = {1: "BT.709", 2: "BT.470-2 M", 3: "BT.470-2 B,G", 4: "SMPTE 170M", 5: "SMPTE 240M", 6: "linear", 7: "sRGB"}
MATRIX = {1: "BT.709", 2: "FCC", 3: "BT.470-2 B,G", 4: "SMPTE 170M (BT.601)", 5: "SMPTE 240M"}
WINDOWS_KEYS = ("driver", "driver_provider", "driver_version", "driver_date", "service", "manufacturer",
                "hardware_ids", "instance_id", "location")


def _fps_text(fps) -> str:
    return " / ".join(f"{f:g}" for f in fps)


def camera_report(usb, windows: dict[str, str], qt_formats=()) -> list[tuple[str, list[tuple[str, str]]]]:
    """Sections of (label, value) rows describing the gun camera; `usb` is a usb_info.UsbRead or None."""
    from gaime.i18n import t
    from gaime.usb_info import SPEEDS, TERMINAL_TYPES, parse
    sections = []
    d = parse(usb.device, usb.config) if usb is not None and usb.config else None
    strings = usb.strings if usb is not None else {}

    def text(idx: int) -> str:
        return strings.get(idx, t("cam.r.unreadable")) if idx else t("cam.r.none")

    if d is not None:
        speed = SPEEDS.get(usb.speed) if usb.speed is not None else None
        sections.append((t("cam.r.usb"), [
            (t("cam.r.manufacturer"), text(d.strings["manufacturer"])),
            (t("cam.r.product"), text(d.strings["product"])),
            (t("cam.r.serial"), text(d.strings["serial"])),
            ("VID:PID", f"{d.vid:04X}:{d.pid:04X}"),
            (t("cam.r.device_version"), d.device_version),
            (t("cam.r.usb_version"), d.usb_version),
            (t("cam.r.speed"), speed or t("cam.r.unknown")),
            (t("cam.r.power"), f"{d.max_power_ma} mA"),
        ]))
        cam = [
            (t("cam.r.interface"), text(d.interface_name_index)),
            (t("cam.r.uvc"), d.uvc_version),
            (t("cam.r.clock"), f"{d.clock_hz / 1e6:g} MHz"),
            (t("cam.r.sensor"), TERMINAL_TYPES.get(d.terminal_type, f"0x{d.terminal_type:04X}")),
            (t("cam.r.camera_controls"), ", ".join(d.camera_controls) or t("cam.r.none")),
            (t("cam.r.image_controls"), ", ".join(d.processing_controls) or t("cam.r.none")),
        ]
        for e in d.extensions:
            cam.append((t("cam.r.extension", n=e.unit),
                        t("cam.r.extension_value", name=text(e.name_index), n=e.controls, guid=e.guid)))
        if d.color:
            p, tr, m = d.color
            cam.append((t("cam.r.color"),
                        f"{COLOR_PRIMARIES.get(p, p)} · {TRANSFER.get(tr, tr)} · {MATRIX.get(m, m)}"))
        if d.interrupt_endpoint:
            addr, size = d.interrupt_endpoint
            cam.append((t("cam.r.status_endpoint"), f"0x{addr:02X}, {size} B"))
        sections.append((t("cam.r.camera"), cam))
        sections.append((t("cam.r.formats"), [
            (f"{fr.width}×{fr.height} {f.name}",
             t("cam.r.frame_value", fps=_fps_text(fr.fps), kb=round(fr.max_frame_bytes / 1024)))
            for f in d.formats for fr in f.frames]))
        sections.append((t("cam.r.bandwidth"), [
            (t("cam.r.alt", n=alt), f"{per_uframe * 8000 / 1e6:g} MB/s ({per_uframe} B / 125 µs)")
            for alt, per_uframe, _name in d.bandwidths]))
    else:
        rows: dict[str, list[float]] = {}
        for f in qt_formats:
            res, pix = f.resolution(), f.pixelFormat().name.replace("Format_", "")
            rows.setdefault(f"{res.width()}×{res.height()} {pix}", []).append(f.maxFrameRate())
        sections.append((t("cam.r.formats"), [(k, t("cam.r.fps_value", fps=_fps_text(sorted(v, reverse=True))))
                                             for k, v in rows.items()]))
        if usb is not None and usb.error:
            sections.append((t("cam.r.usb"), [(t("cam.r.error"), usb.error)]))
    win = [(t(f"cam.r.win.{k}"), windows[k]) for k in WINDOWS_KEYS if windows.get(k)]
    if win:
        sections.append((t("cam.r.windows"), win))
    return sections


def report_text(sections: list[tuple[str, list[tuple[str, str]]]]) -> str:
    """Plain text with aligned columns (shown in the tab and copied to the clipboard)."""
    width = max((len(label) for _title, rows in sections for label, _v in rows), default=0)
    out = []
    for title, rows in sections:
        out.append(title)
        out += [f"  {label.ljust(width)}  {value}" for label, value in rows]
        out.append("")
    return "\n".join(out).rstrip() + "\n"
