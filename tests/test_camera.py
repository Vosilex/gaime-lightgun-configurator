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
