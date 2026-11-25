from gaime.report import TouchSample, parse_touch


def test_parse_idle():
    s = parse_touch(bytes([0x01, 0x02, 0x3D, 0x13, 0x7C, 0x15]))
    assert s == TouchSample(trigger=False, in_range=True, x=4925, y=5500)


def test_parse_trigger():
    s = parse_touch([0x01, 0x03, 0xF0, 0x01, 0x93, 0x04])
    assert s.trigger and s.x == 496 and s.y == 1171


def test_parse_rejects_wrong_id_or_short():
    assert parse_touch(bytes([0x02, 0, 0, 0, 0, 0])) is None
    assert parse_touch(bytes([0x01, 0x02, 0x00])) is None
