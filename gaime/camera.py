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
