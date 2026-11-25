from gaime.winusb_keys import boot_report_changes, is_winusb

EMPTY = bytes(8)


def rep(*codes):
    return bytes([0, 0, *codes] + [0] * (6 - len(codes)))


def test_press_and_release_single_button():
    held, ev = boot_report_changes(set(), rep(0x2C))
    assert held == {"A"} and ev == [("A", True)]
    held, ev = boot_report_changes(held, EMPTY)
    assert held == set() and ev == [("A", False)]


def test_two_buttons_and_partial_release():
    held, ev = boot_report_changes(set(), rep(0x05, 0x06))
    assert held == {"B", "COIN"} and sorted(ev) == [("B", True), ("COIN", True)]
    held, ev = boot_report_changes(held, rep(0x06))
    assert held == {"COIN"} and ev == [("B", False)]


def test_unknown_codes_and_rollover_are_ignored():
    held, ev = boot_report_changes(set(), rep(0x04, 0x14))  # 'a' is not a gun button, Q is PAUSE
    assert held == {"PAUSE"} and ev == [("PAUSE", True)]
    held2, ev2 = boot_report_changes(held, rep(0x01, 0x01, 0x01))  # ErrorRollOver: keep state
    assert held2 == held and ev2 == []


def test_short_report_is_ignored():
    assert boot_report_changes({"A"}, b"\x00\x00") == ({"A"}, [])


def test_is_winusb():
    assert is_winusb("WinUSB") and is_winusb("winusb")
    assert not is_winusb("HidUsb") and not is_winusb(None)
