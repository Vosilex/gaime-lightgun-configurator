import numpy as np

from gaime.camera import is_gun_camera, yuyv_to_gray


def test_yuyv_to_gray_keeps_every_byte_and_drops_stride_padding():
    w, h, stride = 2, 2, 6  # 2 px * 2 bytes = 4 used bytes + 2 padding per row
    data = bytes([1, 2, 3, 4, 99, 99,
                  5, 6, 7, 8, 99, 99])
    img = yuyv_to_gray(data, w, h, stride)
    assert img.shape == (2, 4) and img.dtype == np.uint8
    assert img.tolist() == [[1, 2, 3, 4], [5, 6, 7, 8]]


def test_is_gun_camera():
    assert is_gun_camera("Dashine UVC")
    assert not is_gun_camera("Iriun Webcam")


# --- camera selector (two guns) ------------------------------------------------------------
from gaime.camera import camera_label, gun_cameras  # noqa: E402

GUN_CAM_ID = rb"\\?\usb#vid_2e2c&pid_0631&mi_03#6&2211fd28&0&0003#{e5323777-f976-4f5b-9b55-b94699c46e44}\global"


class FakeCam:
    def __init__(self, desc, dev_id):
        self._d, self._i = desc, dev_id

    def description(self):
        return self._d

    def id(self):
        return self._i


def test_gun_cameras_keeps_only_gun_cameras_and_resolves_their_port():
    cams = [FakeCam("Iriun Webcam", rb"\?\root#devgen#x"), FakeCam("Dashine UVC", GUN_CAM_ID)]
    seen = []

    def resolve(iid):
        seen.append(iid)
        return r"USB\VID_2E2C&PID_0631\5&376ABA2D&0&3"

    out = gun_cameras(cams, resolve)
    assert [(port, cam.description()) for port, cam in out] == [(r"USB\VID_2E2C&PID_0631\5&376ABA2D&0&3", "Dashine UVC")]
    assert seen == [r"USB\VID_2E2C&PID_0631&MI_03\6&2211FD28&0&0003"]


def test_camera_label():
    port = r"USB\VID_2E2C&PID_0631\5&376ABA2D&0&3"
    assert camera_label(port, 1) == "Port USB 3 — Pistolet 2"
    assert camera_label(port, None) == "Port USB 3"
    assert camera_label(None, None) == "Kamera pistoletu"
