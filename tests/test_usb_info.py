from gaime.usb_info import parse
from tests.data_gaime_descriptors import CONFIG, DEVICE


def test_parse_gaime_camera_descriptors():
    d = parse(DEVICE, CONFIG)
    assert (d.vid, d.pid, d.device_version, d.usb_version, d.max_power_ma) == (0x2E2C, 0x0631, "4.19", "2.00", 500)
    assert d.uvc_version == "1.10" and d.clock_hz == 48_000_000
    assert d.terminal_type == 0x0201 and d.camera_controls == [] and d.processing_controls == []
    assert [(e.unit, e.controls, e.enabled) for e in d.extensions] == [(3, 2, [0, 1]), (5, 4, [0, 1, 2, 3])]
    assert d.extensions[0].guid == "302e2018-6311-4a2e-ba2c-6890eb334016"
    assert [f.name for f in d.formats] == ["YUY2"] and d.formats[0].bits_per_pixel == 16
    frames = [(f.width, f.height, f.fps) for f in d.formats[0].frames]
    assert frames == [(320, 240, [30.0, 20.0, 15.0]), (640, 360, [30.0, 20.0, 15.0]),
                      (1280, 720, [10.0, 5.0, 2.0]), (1920, 1080, [5.0, 2.0])]
    # 4.096 / 8.192 / 16.384 / 24.576 MB/s, as the gun's own alternate-setting names say
    assert [b[1] * 8000 for b in d.bandwidths] == [4_096_000, 8_192_000, 16_384_000, 24_576_000]
    assert d.color == (1, 1, 4) and d.interrupt_endpoint == (0x84, 16)


def test_parse_tolerates_empty_input():
    d = parse(b"", b"")
    assert d.formats == [] and d.extensions == []
