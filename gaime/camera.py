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
