from types import SimpleNamespace

import pytest

from gaime.output_vigem import AXIS_MAX, AXIS_MIN, X360Output, vigem_available

BUTTONS = SimpleNamespace(**{f"XUSB_GAMEPAD_{n}": 1 << i for i, n in enumerate(
    ("DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT", "START", "BACK", "LEFT_THUMB", "RIGHT_THUMB",
     "LEFT_SHOULDER", "RIGHT_SHOULDER", "A", "B", "X", "Y"))})


class FakePad:
    def __init__(self):
        self.buttons, self.lt, self.rt, self.stick, self.updates, self.removed = set(), 0, 0, (0, 0), 0, False
        self.right = (0, 0)

    def press_button(self, b):
        self.buttons.add(b)

    def release_button(self, b):
        self.buttons.discard(b)

    def left_trigger(self, v):
        self.lt = v

    def right_trigger(self, v):
        self.rt = v

    def left_joystick(self, x, y):
        self.stick = (x, y)

    def right_joystick(self, x, y):
        self.right = (x, y)

    def reset(self):
        self.buttons, self.lt, self.rt, self.stick, self.right = set(), 0, 0, (0, 0), (0, 0)

    def update(self):
        self.updates += 1


class FakeLib:
    XUSB_BUTTON = BUTTONS

    def __init__(self):
        self.pads = []

    def VX360Gamepad(self):  # noqa: N802 - vgamepad's name
        pad = FakePad()
        self.pads.append(pad)
        return pad


class FakeSend:
    def __init__(self):
        self.calls = []

    def mouse(self, b, down):
        self.calls.append(("mouse", b, down))

    def key(self, vk, down):
        self.calls.append(("key", vk, down))


def ready(lib=None):
    lib = lib or FakeLib()
    out = X360Output(1, loader=lambda: lib, send=FakeSend())
    out.poll()
    return out, lib, lib.pads[-1] if lib.pads else None


def test_starts_free_and_plugs_a_pad_on_poll():
    lib = FakeLib()
    out = X360Output(1, loader=lambda: lib)
    assert out.status() == "free" and lib.pads == []
    out.poll()
    assert out.status() == "ok" and len(lib.pads) == 1
    out.poll()
    assert len(lib.pads) == 1  # one pad per output


def test_not_installed_when_the_bus_is_missing():
    out = X360Output(1, loader=lambda: None)
    out.poll()
    assert out.status() == "not_installed"
    out.move(10, 10)
    out.pad_button("A", True)  # no crash without a pad


def test_pad_error_reports_not_installed():
    class Broken(FakeLib):
        def VX360Gamepad(self):  # noqa: N802
            raise RuntimeError("Error: VIGEM_ERROR_BUS_NOT_FOUND")
    out = X360Output(1, loader=lambda: Broken())
    out.poll()
    assert out.status() == "not_installed"


def test_move_maps_the_monitor_to_the_full_stick_with_y_up():
    """Default aim stick: the right one."""
    out, _, pad = ready()
    out.set_monitor((100, 0, 1001, 501))
    out.move(100, 0)
    assert pad.right == (AXIS_MIN, AXIS_MAX)  # top-left of the screen = stick left and up
    out.move(1100, 500)
    assert pad.right == (AXIS_MAX, AXIS_MIN)
    out.move(600, 250)
    assert pad.right == (0, 0) or all(abs(v) <= 1 for v in pad.right)
    out.move(-50, 9999)
    assert pad.right == (AXIS_MIN, AXIS_MIN)  # clamped
    assert pad.updates >= 4


def test_buttons_triggers_and_dpad():
    out, _, pad = ready()
    out.pad_button("A", True)
    out.pad_button("UP", True)
    assert pad.buttons == {BUTTONS.XUSB_GAMEPAD_A, BUTTONS.XUSB_GAMEPAD_DPAD_UP}
    out.pad_button("A", False)
    assert pad.buttons == {BUTTONS.XUSB_GAMEPAD_DPAD_UP}
    out.pad_button("LT", True)
    out.pad_button("RT", True)
    assert (pad.lt, pad.rt) == (255, 255)
    out.pad_button("LT", False)
    assert pad.lt == 0
    out.offscreen_fire(True)
    assert BUTTONS.XUSB_GAMEPAD_Y in pad.buttons
    assert out.offscreen_needs_move is False


def test_mouse_and_keys_go_to_the_real_mouse_and_keyboard():
    out, _, _ = ready()
    out.mouse("left", True)
    out.key(0x20, False)
    assert out._send.calls == [("mouse", "left", True), ("key", 0x20, False)]


def test_close_unplugs_and_a_later_poll_plugs_again():
    out, lib, pad = ready()
    out.pad_button("B", True)
    out.close()
    assert out.status() == "free" and pad.buttons == set() and out._pad is None
    out.pad_button("B", True)  # ignored while closed
    out.poll()
    assert len(lib.pads) == 2 and out.status() == "ok"


def test_vigem_available():
    assert vigem_available(loader=lambda: FakeLib()) is True
    assert vigem_available(loader=lambda: None) is False


def test_tests_never_load_the_real_library():
    from gaime import output_vigem
    assert output_vigem.load_vgamepad() is None  # conftest stub


def test_aim_on_the_right_stick_and_switching_centres_the_old_one():
    out, _, pad = ready()
    out.set_monitor((0, 0, 1001, 501))
    out.set_stick("right")
    out.move(0, 0)
    assert pad.right == (AXIS_MIN, AXIS_MAX) and pad.stick == (0, 0)
    out.set_stick("left")
    assert pad.right == (0, 0)  # the stick that no longer aims goes back to the centre
    out.move(1000, 500)
    assert pad.stick == (AXIS_MAX, AXIS_MIN) and pad.right == (0, 0)
    out.set_stick("sideways")  # unknown value: ignored
    assert out.stick == "left"
