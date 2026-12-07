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
    out.pad_button("Y", True)
    assert BUTTONS.XUSB_GAMEPAD_Y in pad.buttons
    assert not hasattr(out, "offscreen_fire")  # no offscreen shot on a pad: Y is an ordinary button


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


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def velocity_pad(deadzone=0):
    lib, clock = FakeLib(), Clock()
    out = X360Output(1, loader=lambda: lib, send=FakeSend(), clock=clock, ticker=False)
    out.poll()
    out.set_monitor((0, 0, 1000, 500))
    out.set_velocity(True, 1.0, deadzone)
    return out, lib.pads[-1], clock


def test_velocity_aiming_deflects_while_moving_and_centres_when_still():
    out, pad, clock = velocity_pad()
    out.move(500, 250)
    clock.t += 0.025
    out.move(550, 250)  # 50 px right in 50 ms window -> 1000 px/s = half of full speed at 1000 px width
    out.tick()
    assert pad.right[0] == pytest.approx(AXIS_MAX / 2, abs=2) and pad.right[1] == 0
    clock.t += 0.1  # no reports: the gun is still
    out.tick()
    assert pad.right == (0, 0)


def test_velocity_moves_do_not_place_the_stick_and_y_is_up():
    out, pad, clock = velocity_pad(deadzone=20)
    out.move(500, 250)
    assert pad.right == (0, 0)  # move() only records; the ticker sets the stick
    clock.t += 0.01
    out.move(500, 249)  # a tiny move up still clears the game's deadzone
    out.tick()
    assert pad.right[0] == 0 and pad.right[1] >= round(0.2 * AXIS_MAX)


def test_turning_velocity_off_centres_the_stick_and_returns_to_position_aiming():
    out, pad, clock = velocity_pad()
    out.move(500, 250)
    clock.t += 0.02
    out.move(900, 250)
    out.tick()
    assert pad.right != (0, 0)
    out.set_velocity(False, 1.0, 20)
    assert pad.right == (0, 0) and out.velocity is None
    out.move(0, 0)
    assert pad.right == (AXIS_MIN, AXIS_MAX)


def test_velocity_settings_apply_without_losing_the_mode():
    out, _, _ = velocity_pad()
    out.set_velocity(True, 2.5, 30)
    assert out.velocity.scale == 2.5 and out.velocity.deadzone == pytest.approx(0.3)


def test_ticker_thread_runs_only_while_plugged_with_velocity_on():
    lib = FakeLib()
    out = X360Output(1, loader=lambda: lib, send=FakeSend())
    out.set_velocity(True, 1.0, 20)
    assert out._thread is None  # no pad yet
    out.poll()
    assert out._thread is not None and out._thread.is_alive()
    out.set_velocity(False, 1.0, 20)
    assert out._thread is None
    out.set_velocity(True, 1.0, 20)
    thread = out._thread
    out.close()
    assert out._thread is None and not thread.is_alive()


def gesture_pad(stick="right", velocity=False):
    lib, clock = FakeLib(), Clock()
    out = X360Output(1, loader=lambda: lib, send=FakeSend(), clock=clock, ticker=False)
    out.poll()
    out.set_monitor((0, 0, 1000, 500))
    out.set_stick(stick)
    out.set_velocity(velocity, 1.0, 20)
    out.set_gestures(True, 40)
    return out, lib.pads[-1], clock


def sweep_right(out, clock):
    for i in range(31):
        out.move(100 + i * 25, 250)  # 750 px in 0.15 s
        clock.t += 0.005


def test_a_swipe_flicks_the_other_stick_then_releases_it():
    out, pad, clock = gesture_pad()
    sweep_right(out, clock)
    assert pad.stick == (AXIS_MAX, 0)  # left stick flicked right; the right stick still aims
    clock.t += 0.05  # the swipe was recognised half-way (400 px), 0.075 s ago
    out.tick()
    assert pad.stick == (AXIS_MAX, 0)
    clock.t += 0.1
    out.tick()
    assert pad.stick == (0, 0)


def test_gestures_go_to_the_right_stick_when_the_left_one_aims_and_work_with_velocity():
    out, pad, clock = gesture_pad(stick="left", velocity=True)
    for i in range(31):
        out.move(500, 450 - i * 12)  # up
        clock.t += 0.005
    assert pad.right == (0, AXIS_MAX)


def test_turning_gestures_off_or_switching_sticks_releases_the_flick():
    out, pad, clock = gesture_pad()
    sweep_right(out, clock)
    out.set_gestures(False, 40)
    assert pad.stick == (0, 0) and out.gestures is None
    out.set_gestures(True, 40)
    clock.t += 1
    sweep_right(out, clock)
    out.set_stick("left")
    assert pad.stick == (0, 0)


def test_gestures_off_by_default_and_ticker_runs_for_gestures_alone():
    lib = FakeLib()
    out = X360Output(1, loader=lambda: lib, send=FakeSend())
    out.poll()
    assert out.gestures is None and out._thread is None
    out.set_gestures(True, 40)
    assert out._thread is not None
    out.close()
    assert out._thread is None


# The ViGEmBus driver uninstalled while the program runs -------------------------------------------------------
import gaime.output_vigem as ov  # noqa: E402
from gaime.output_vigem import bus_state as real_bus_state  # noqa: E402  (conftest stubs the module's one)
from gaime.output_vigem import load_vgamepad as real_load_vgamepad  # noqa: E402

BUS = r"\?\root#system#0001#{96e42b22-f5e9-42f8-b043-ed0f932f014f}"


@pytest.fixture
def bus(monkeypatch):
    present = {BUS}
    monkeypatch.setattr(ov, "bus_paths", lambda: frozenset(present))
    monkeypatch.setattr(ov, "_connected", None)
    monkeypatch.setattr(ov, "_stale", False)
    return present


def test_bus_state_turns_stale_once_a_connected_bus_disappears(bus):
    assert real_bus_state() == "ok"
    ov._connected = frozenset({BUS})  # vgamepad connected to it
    bus.clear()
    assert real_bus_state() == "stale"
    bus.add(BUS)  # reinstalled: vgamepad's connection is still the dead one
    assert real_bus_state() == "stale"


def test_bus_missing_before_vgamepad_connected_is_not_stale(bus):
    bus.clear()
    assert real_bus_state() == "missing"
    bus.add(BUS)
    assert real_bus_state() == "ok"


def test_vgamepad_is_never_imported_without_a_bus(bus, monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "vgamepad", None)  # any import attempt raises, never the real one
    monkeypatch.setattr(ov, "bus_state", real_bus_state)
    bus.clear()
    imports = []
    real_import = __import__

    def spy(name, *a, **k):
        imports.append(name)
        return real_import(name, *a, **k)
    monkeypatch.setattr("builtins.__import__", spy)
    assert real_load_vgamepad() is None
    monkeypatch.setattr("builtins.__import__", real_import)
    assert "vgamepad" not in imports and ov._connected is None


def test_uninstalled_bus_drops_the_pad_without_calling_the_driver():
    state = {"v": "ok"}
    lib = FakeLib()
    out = X360Output(1, loader=lambda: lib, send=FakeSend(), ticker=False, bus=lambda: state["v"])
    out.poll()
    pad = lib.pads[-1]
    out.set_monitor((0, 0, 1000, 500))
    out.move(0, 0)
    updates = pad.updates
    state["v"] = "stale"
    out.poll()
    assert out.status() == "restart_needed" and out._pad is None
    out.move(500, 250)
    out.pad_button("A", True)
    out.close()
    out.poll()
    assert pad.updates == updates and len(lib.pads) == 1  # nothing more reached the driver, no new pad


def test_missing_bus_never_plugs_a_pad_and_reports_not_installed():
    lib = FakeLib()
    out = X360Output(1, loader=lambda: lib, send=FakeSend(), ticker=False, bus=lambda: "missing")
    out.poll()
    assert out.status() == "not_installed" and lib.pads == []


def test_close_after_the_bus_vanished_does_not_reset_the_pad():
    state = {"v": "ok"}
    lib = FakeLib()
    out = X360Output(1, loader=lambda: lib, send=FakeSend(), ticker=False, bus=lambda: state["v"])
    out.poll()
    pad = lib.pads[-1]
    updates = pad.updates
    state["v"] = "missing"
    out.close()
    assert pad.updates == updates and out.status() == "not_installed"


def test_no_pad_offered_when_the_bus_is_stale(bus, monkeypatch):
    monkeypatch.setattr(ov, "bus_state", real_bus_state)
    monkeypatch.setattr(ov, "load_vgamepad", lambda: pytest.fail("vgamepad must not be touched"))
    ov._connected = frozenset({BUS})
    bus.clear()
    assert not vigem_available()
    bus.add(BUS)  # reinstalled while running: still not offered (the old connection is dead)
    assert not vigem_available()


def test_dpad_gestures_press_the_dpad_instead_of_the_stick():
    out, pad, clock = gesture_pad()
    out.set_gesture_target("dpad")
    sweep_right(out, clock)
    assert BUTTONS.XUSB_GAMEPAD_DPAD_RIGHT in pad.buttons and pad.stick == (0, 0)
    clock.t += 0.2
    out.tick()
    assert BUTTONS.XUSB_GAMEPAD_DPAD_RIGHT not in pad.buttons


def test_switching_the_gesture_target_releases_a_held_gesture():
    out, pad, clock = gesture_pad()
    out.set_gesture_target("dpad")
    sweep_right(out, clock)
    out.set_gesture_target("stick")
    assert pad.buttons == set() and out.gesture_target == "stick"
    clock.t += 1
    sweep_right(out, clock)
    assert pad.stick == (AXIS_MAX, 0)
    out.set_gesture_target("dpad")
    assert pad.stick == (0, 0)
    out.set_gesture_target("nose")  # unknown: ignored
    assert out.gesture_target == "dpad"
