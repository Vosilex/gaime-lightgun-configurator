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


def _usb():
    from gaime.usb_info import UsbRead
    from tests.data_gaime_descriptors import CONFIG, DEVICE
    return UsbRead(DEVICE, CONFIG, {1: "Tassei Denki Co.,Ltd", 2: "GAIME v1", 11: "Dashine UVC", 12: "lombo xu0"}, 2)


def test_camera_report_from_descriptors_and_windows():
    from gaime.camera import camera_report, report_text
    text = report_text(camera_report(_usb(), {"driver": "USB Video Device", "service": "usbvideo"}))
    for expected in ("Tassei Denki Co.,Ltd", "2E2C:0631", "High Speed (480 Mb/s)", "Wersja UVC", "1.10",
                     "lombo xu0 — kontrolki: 2", "640×360 YUY2", "30 / 20 / 15 kl/s", "24.576 MB/s",
                     "USB Video Device", "usbvideo"):
        assert expected in text, expected
    assert "Numer seryjny" in text and "nie do odczytania" in text  # serial string the gun does not return
    rows = [ln for ln in text.splitlines() if ln.startswith("  ")]
    value_columns = {len(ln) - len(ln[ln.find("  ", 2):].lstrip()) for ln in rows}
    assert len(value_columns) == 1  # every value starts in the same column


def test_camera_report_falls_back_to_qt_formats():
    from gaime.camera import camera_report, report_text
    from gaime.usb_info import UsbRead

    class Size:
        def __init__(self, w, h):
            self.w, self.h = w, h

        def width(self):
            return self.w

        def height(self):
            return self.h

    class Pix:
        name = "Format_YUYV"

    class Fmt:
        def __init__(self, fps):
            self.fps = fps

        def resolution(self):
            return Size(640, 360)

        def pixelFormat(self):
            return Pix()

        def maxFrameRate(self):
            return self.fps

    text = report_text(camera_report(UsbRead(error="hub not found"), {}, [Fmt(15.0), Fmt(30.0)]))
    assert "640×360 YUYV" in text and "30 / 15 kl/s" in text and "hub not found" in text


class _Size:
    def __init__(self, w, h):
        self._w, self._h = w, h

    def width(self):
        return self._w

    def height(self):
        return self._h


class _Fmt:
    def __init__(self, w, h, fps, pix=None):
        from PySide6.QtMultimedia import QVideoFrameFormat
        self.w, self.h, self.fps = w, h, fps
        self._pix = pix or QVideoFrameFormat.Format_YUYV

    def resolution(self):
        return _Size(self.w, self.h)

    def pixelFormat(self):
        return self._pix

    def maxFrameRate(self):
        return self.fps


GUN_FORMATS = [_Fmt(1920, 1080, 5), _Fmt(1920, 1080, 2), _Fmt(320, 240, 15), _Fmt(320, 240, 30),
               _Fmt(640, 360, 15), _Fmt(640, 360, 30), _Fmt(1280, 720, 10), _Fmt(1280, 720, 2)]


def test_resolution_choices_sorted_with_best_fps():
    from PySide6.QtMultimedia import QVideoFrameFormat
    from gaime.camera import resolution_choices
    fmts = GUN_FORMATS + [_Fmt(800, 600, 60, QVideoFrameFormat.Format_NV12)]  # not YUYV: skipped
    assert resolution_choices(fmts) == [((320, 240), 30), ((640, 360), 30), ((1280, 720), 10), ((1920, 1080), 5)]


def test_pick_format_takes_the_fastest_of_the_resolution_else_the_default():
    from gaime.camera import pick_format
    f = pick_format(GUN_FORMATS, (1280, 720))
    assert (f.w, f.h, f.fps) == (1280, 720, 10)
    f = pick_format(GUN_FORMATS, (999, 1))  # not offered by this camera -> 640x360
    assert (f.w, f.h, f.fps) == (640, 360, 30)
    assert pick_format([], (640, 360)) is None


def test_resolution_label():
    from gaime.camera import resolution_label
    assert resolution_label((1280, 720), 10) == "1280×720 · do 10 kl/s"
