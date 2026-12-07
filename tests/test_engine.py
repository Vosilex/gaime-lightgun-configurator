import pytest

from gaime.config import Action, Config, Profile
from gaime.engine import Engine
from gaime.report import TouchSample
from tests.fakes import GUN, PORT, PRIM, TOUCH_ID, FakeHidHide, FakeOutput, FakeReader

# raw 0..10000 -> monitor 1920x1080 (what a perfect calibration would give)
SCALE_H = [[0.192, 0.0, 0.0], [0.0, 0.108, 0.0], [0.0, 0.0, 1.0]]


@pytest.fixture(autouse=True)
def _reset():
    FakeReader.instances.clear()


def make_engine(cfg=None, guns=None, spawn=None):
    out, hh = FakeOutput(), FakeHidHide()
    state = {"guns": [GUN] if guns is None else guns}
    eng = Engine(cfg or Config(), hh, [out, FakeOutput()], app_paths=["C:\\app.exe"],
                 find=lambda: state["guns"], reader_factory=FakeReader,
                 monitors=lambda: [PRIM], vdesk=lambda: (0, 0, 1920, 1080),
                 spawn=spawn or (lambda fn: fn()), clock=lambda: 1.0)
    return eng, out, hh, state


def test_engine_hides_new_gun_and_registers_app():
    eng, out, hh, _ = make_engine()
    eng.start()
    assert hh.apps == ["C:\\app.exe"] and hh.cloaked
    assert hh.hidden_ids == [TOUCH_ID]
    assert eng.status() == {PORT: "active"}
    assert eng.config.slots[0].port_id == PORT


def test_engine_moves_cursor_through_calibration():
    cfg = Config(slots=[Profile(PORT, calibration=SCALE_H, monitor=PRIM), Profile.for_slot(1)])
    eng, out, _, _ = make_engine(cfg)
    eng.start()
    FakeReader.instances[-1].on_sample(TouchSample(False, True, 5000, 5000))
    assert out.calls == [("move", 960, 540)]
    assert eng.last_screen(0) == pytest.approx((960, 540))


def test_engine_clamps_to_monitor_and_clicks_after_move():
    cfg = Config(slots=[Profile(PORT, calibration=SCALE_H, monitor=PRIM), Profile.for_slot(1)])
    eng, out, _, _ = make_engine(cfg)
    eng.start()
    FakeReader.instances[-1].on_sample(TouchSample(True, True, 10500, 5000))
    assert out.calls == [("move", 1919, 540), ("mouse", "left", True)]


def test_engine_uncalibrated_maps_raw_linearly_to_monitor():
    eng, out, _, _ = make_engine()
    eng.start()
    FakeReader.instances[-1].on_sample(TouchSample(False, True, 10000, 0))
    assert out.calls == [("move", 1919, 0)]


def test_engine_drops_samples_during_offscreen():
    p = Profile(PORT, calibration=SCALE_H, monitor=PRIM)
    p.mapping["B"] = Action("offscreen")
    eng, out, _, _ = make_engine(Config(slots=[p, Profile.for_slot(1)]), spawn=lambda fn: None)
    eng.start()
    eng.mapper_for(0)._begin()  # simulate an offscreen shot in progress
    FakeReader.instances[-1].on_sample(TouchSample(False, True, 5000, 5000))
    assert out.calls == []
    eng.mapper_for(0)._end()
    FakeReader.instances[-1].on_sample(TouchSample(False, True, 5000, 5000))
    assert out.calls == [("move", 960, 540)]


def test_engine_key_from_gun_goes_through_mapping():
    p = Profile(PORT)
    p.mapping["A"] = Action("key", "0x1B")
    eng, out, _, _ = make_engine(Config(slots=[p, Profile.for_slot(1)]))
    eng.start()
    eng.on_key(PORT, "A", True)
    assert out.calls == [("key", 0x1B, True)]
    assert eng.buttons(PORT)["A"] is True


def test_raw_listener_suppresses_output():
    eng, out, _, _ = make_engine()
    eng.start()
    got = []
    eng.set_raw_listener(lambda t, x, y, trig: got.append((t, x, y, trig)))
    FakeReader.instances[-1].on_sample(TouchSample(True, True, 100, 200))
    assert got == [(1.0, 100, 200, True)] and out.calls == []


def test_engine_survives_reader_error_and_reconnects():
    eng, out, _, state = make_engine()
    eng.start()
    first = FakeReader.instances[-1]
    first.on_state("disconnected")
    state["guns"] = []
    eng.poll_devices()
    assert eng.status() == {PORT: "disconnected"}
    state["guns"] = [GUN]
    eng.poll_devices()
    assert len(FakeReader.instances) == 2 and eng.status() == {PORT: "active"}


class SilentReader(FakeReader):
    def start(self):
        self.started = True  # thread not yet reported anything


def test_poll_does_not_duplicate_reader_while_connecting():
    out, hh = FakeOutput(), FakeHidHide()
    eng = Engine(Config(), hh, [out, FakeOutput()], find=lambda: [GUN], reader_factory=SilentReader,
                 monitors=lambda: [PRIM], vdesk=lambda: (0, 0, 1920, 1080), spawn=lambda fn: fn())
    eng.start()
    eng.poll_devices()
    assert len(FakeReader.instances) == 1 and eng.status() == {PORT: "connecting"}


def test_needs_replug_state_is_reported():
    eng, _, _, _ = make_engine()
    eng.start()
    FakeReader.instances[-1].on_state("needs_replug")
    assert eng.status() == {PORT: "needs_replug"}


def test_release_guns_unhides_and_stops():
    eng, _, hh, _ = make_engine()
    eng.start()
    eng.release_guns()
    assert hh.unhidden == [TOUCH_ID] and FakeReader.instances[-1].stopped
    eng.poll_devices()
    assert hh.hidden_ids == [] and eng.status() == {PORT: "released"}


def test_released_flag_and_resume():
    eng, _, hh, _ = make_engine()
    eng.start()
    assert eng.released is False
    eng.release_guns()
    assert eng.released is True
    eng.resume_guns()
    assert eng.released is False and hh.hidden_ids == [TOUCH_ID] and eng.status() == {PORT: "active"}


def test_calibration_stale_when_monitor_changed():
    other = PRIM.__class__("\\\\.\\DISPLAY9", 0, 0, 1280, 720, False)
    cfg = Config(slots=[Profile(PORT, calibration=SCALE_H, monitor=other), Profile.for_slot(1)], game_monitor=other)
    eng, _, _, _ = make_engine(cfg)
    eng.start()
    assert eng.calibration_stale(0) is True


# --- final review fixes -------------------------------------------------------------
class CountingHidHide(FakeHidHide):
    def __init__(self):
        super().__init__()
        self.hide_calls = 0

    def hide(self, iid):
        self.hide_calls += 1
        super().hide(iid)


def test_poll_hides_each_gun_only_once():
    out, hh = FakeOutput(), CountingHidHide()
    eng = Engine(Config(), hh, [out, FakeOutput()], find=lambda: [GUN], reader_factory=FakeReader,
                 monitors=lambda: [PRIM], vdesk=lambda: (0, 0, 1920, 1080), spawn=lambda fn: fn())
    eng.start()
    eng.poll_devices()
    eng.poll_devices()
    assert hh.hide_calls == 1


def test_disconnect_releases_held_trigger():
    eng, out, _, _ = make_engine()
    eng.start()
    FakeReader.instances[-1].on_sample(TouchSample(True, True, 5000, 5000))
    FakeReader.instances[-1].on_state("disconnected")
    assert out.calls[-1] == ("mouse", "left", False)


def test_release_guns_and_stop_release_held_outputs():
    p = Profile(PORT)
    p.mapping["A"] = Action("key", "0x1B")
    eng, out, _, _ = make_engine(Config(slots=[p, Profile.for_slot(1)]))
    eng.start()
    eng.on_key(PORT, "A", True)
    eng.release_guns()
    assert out.calls[-1] == ("key", 0x1B, False)


def test_installing_raw_listener_releases_held_outputs():
    eng, out, _, _ = make_engine()
    eng.start()
    FakeReader.instances[-1].on_sample(TouchSample(True, True, 5000, 5000))
    eng.set_raw_listener(lambda *a: None)
    assert out.calls[-1] == ("mouse", "left", False)


def test_key_autorepeat_dispatches_once():
    p = Profile(PORT)
    p.mapping["A"] = Action("key", "0x1B")
    eng, out, _, _ = make_engine(Config(slots=[p, Profile.for_slot(1)]))
    eng.start()
    for _ in range(5):
        eng.on_key(PORT, "A", True)
    eng.on_key(PORT, "A", False)
    assert out.calls == [("key", 0x1B, True), ("key", 0x1B, False)]


def test_stale_calibration_falls_back_to_linear_on_primary():
    gone = PRIM.__class__(r"\\.\DISPLAY9", 1920, 0, 1920, 1080, False)
    right_h = [[0.192, 0.0, 1920.0], [0.0, 0.108, 0.0], [0.0, 0.0, 1.0]]
    eng, out, _, _ = make_engine(Config(slots=[Profile(PORT, calibration=right_h, monitor=gone), Profile.for_slot(1)],
                                        game_monitor=gone))
    eng.start()
    FakeReader.instances[-1].on_sample(TouchSample(False, True, 5000, 5000))
    assert out.calls == [("move", 960, 540)]


def test_no_monitors_does_not_crash_sample_path():
    out, hh = FakeOutput(), FakeHidHide()
    eng = Engine(Config(), hh, [out, FakeOutput()], find=lambda: [GUN], reader_factory=FakeReader,
                 monitors=lambda: [], vdesk=lambda: (0, 0, 1920, 1080), spawn=lambda fn: fn())
    eng.start()
    FakeReader.instances[-1].on_sample(TouchSample(False, True, 5000, 5000))
    assert len(out.calls) == 1


# --- pause (owner request: pause while settings are open, manual toggle) --------------
def test_paused_engine_does_not_move_the_cursor_but_buttons_work():
    p = Profile(PORT)
    p.mapping["A"] = Action("mouse", "right")
    eng, out, _, _ = make_engine(Config(slots=[p, Profile.for_slot(1)]))
    eng.start()
    eng.set_paused("settings", True)
    FakeReader.instances[-1].on_sample(TouchSample(True, True, 5000, 5000))
    eng.on_key(PORT, "A", True)
    assert out.calls == [("mouse", "left", True), ("mouse", "right", True)]
    assert eng.last_raw(PORT).x == 5000 and eng.buttons(PORT)["TRIGGER"] is True
    assert eng.paused is True


def test_pause_keeps_held_trigger_and_resume_needs_all_reasons_cleared():
    eng, out, _, _ = make_engine()
    eng.start()
    FakeReader.instances[-1].on_sample(TouchSample(True, True, 5000, 5000))
    eng.set_paused("user", True)
    assert out.calls[-1] == ("mouse", "left", True)
    FakeReader.instances[-1].on_sample(TouchSample(False, True, 5000, 5000))
    assert out.calls[-1] == ("mouse", "left", False)
    eng.set_paused("settings", True)
    eng.set_paused("user", False)
    assert eng.paused is True
    eng.set_paused("settings", False)
    assert eng.paused is False


def test_calibration_listener_works_while_paused():
    eng, out, _, _ = make_engine()
    eng.start()
    eng.set_paused("user", True)
    got = []
    eng.set_raw_listener(lambda t, x, y, trig: got.append(x))
    FakeReader.instances[-1].on_sample(TouchSample(False, True, 1234, 5000))
    assert got == [1234] and out.calls == []


def test_toggle_user_pause_flips_and_reports_state():
    eng, _, _, _ = make_engine()
    eng.start()
    assert eng.toggle_user_pause() is True and eng.paused
    assert eng.toggle_user_pause() is False and not eng.paused


# --- WinUSB key reader (auto, by detected driver) -----------------------------------
class FakeKeyReader:
    instances = []

    def __init__(self, port, on_key):
        self.port, self.on_key = port, on_key
        self.alive, self.stopped = True, False
        FakeKeyReader.instances.append(self)

    def start(self):
        pass

    def stop(self):
        self.stopped, self.alive = True, False


def make_engine_with_driver(driver):
    FakeKeyReader.instances.clear()
    out, hh, state = FakeOutput(), FakeHidHide(), {"driver": driver}
    eng = Engine(Config(), hh, [out, FakeOutput()], find=lambda: [GUN], reader_factory=FakeReader,
                 monitors=lambda: [PRIM], vdesk=lambda: (0, 0, 1920, 1080), spawn=lambda fn: fn(),
                 key_driver=lambda port: state["driver"], key_reader_factory=FakeKeyReader)
    return eng, out, state


def test_winusb_driver_starts_key_reader_and_reports_driver():
    eng, out, _ = make_engine_with_driver("WinUSB")
    eng.start()
    assert len(FakeKeyReader.instances) == 1 and eng.key_driver(PORT) == "WinUSB"
    eng.poll_devices()
    assert len(FakeKeyReader.instances) == 1  # not duplicated


def test_hidusb_driver_starts_no_key_reader():
    eng, _, _ = make_engine_with_driver("HidUsb")
    eng.start()
    assert FakeKeyReader.instances == [] and eng.key_driver(PORT) == "HidUsb"


def test_driver_change_starts_and_stops_key_reader():
    eng, _, state = make_engine_with_driver("HidUsb")
    eng.start()
    state["driver"] = "WinUSB"
    eng.poll_devices()
    assert len(FakeKeyReader.instances) == 1
    state["driver"] = "HidUsb"
    eng.poll_devices()
    assert FakeKeyReader.instances[0].stopped


def test_dead_key_reader_is_restarted():
    eng, _, _ = make_engine_with_driver("WinUSB")
    eng.start()
    FakeKeyReader.instances[0].alive = False
    eng.poll_devices()
    assert len(FakeKeyReader.instances) == 2


# --- "pause" as a mappable action ------------------------------------------------------
def test_mapped_button_toggles_pause_and_can_resume_while_paused():
    p = Profile(PORT)
    p.mapping["COIN"] = Action("pause")
    eng, out, _, _ = make_engine(Config(slots=[p, Profile.for_slot(1)]))
    eng.start()
    eng.on_key(PORT, "COIN", True)
    eng.on_key(PORT, "COIN", False)
    assert eng.paused is True
    eng.on_key(PORT, "COIN", True)
    eng.on_key(PORT, "COIN", False)
    assert eng.paused is False and out.calls == []


def test_trigger_mapped_to_pause_works_while_paused():
    p = Profile(PORT)
    p.mapping["TRIGGER"] = Action("pause")
    eng, _, _, _ = make_engine(Config(slots=[p, Profile.for_slot(1)]))
    eng.start()
    r = FakeReader.instances[-1]
    r.on_sample(TouchSample(True, True, 5000, 5000))
    r.on_sample(TouchSample(False, True, 5000, 5000))
    assert eng.paused is True
    r.on_sample(TouchSample(True, True, 5000, 5000))
    assert eng.paused is False


# --- calibration controlled by gun buttons (fixes #1) ------------------------------------
def test_button_listener_gets_gun_buttons_regardless_of_mapping():
    p = Profile(PORT)
    p.mapping["A"] = Action("key", "0x1B")
    eng, out, _, _ = make_engine(Config(slots=[p, Profile.for_slot(1)]))
    eng.start()
    got = []
    eng.set_button_listener(lambda port, b, down: got.append((b, down)))
    eng.on_key(PORT, "A", True)
    eng.on_key(PORT, "A", False)
    assert got == [("A", True), ("A", False)] and out.calls == []
    eng.set_button_listener(None)
    eng.on_key(PORT, "A", True)
    assert out.calls == [("key", 0x1B, True)]


def test_button_listener_works_while_paused():
    eng, _, _, _ = make_engine()
    eng.start()
    eng.set_paused("user", True)
    got = []
    eng.set_button_listener(lambda port, b, down: got.append(b))
    eng.on_key(PORT, "B", True)
    assert got == ["B"]


# --- two guns: ports routed to slots (cursor / vJoy) ------------------------------------
from gaime.devices import GunInfo  # noqa: E402

PORT_B = r"USB\VID_2E2C&PID_0631\5&376ABA2D&0&4"
GUN_B = GunInfo(port_id=PORT_B, touch_path=b"path-b", touch_instance_id=r"HID\B")


class PollingOutput(FakeOutput):
    def __init__(self):
        super().__init__()
        self.polls, self.closed = 0, 0

    def poll(self):
        self.polls += 1

    def close(self):
        self.closed += 1


def two_gun_engine(cfg=None, guns=(GUN,)):
    out0, out1 = FakeOutput(), PollingOutput()
    state = {"guns": list(guns)}
    eng = Engine(cfg or Config(), FakeHidHide(), [out0, out1], find=lambda: state["guns"],
                 reader_factory=FakeReader, monitors=lambda: [PRIM], vdesk=lambda: (0, 0, 1920, 1080),
                 spawn=lambda fn: fn(), key_driver=lambda p: None)
    return eng, out0, out1, state


def reader_for(port):
    return [r for r in FakeReader.instances if r.info.port_id == port][-1]


def test_unassigned_gun_auto_assigns_to_empty_slot0_only():
    eng, _, _, _ = two_gun_engine(guns=(GUN, GUN_B))
    eng.start()
    assert eng.config.slots[0].port_id == PORT and eng.config.slots[1].port_id is None
    assert eng.slot_state(1) == "unassigned" and eng.known_ports() == [PORT, PORT_B]


def test_gun_on_slot1_drives_only_output1():
    eng, out0, out1, _ = two_gun_engine()
    eng.start()
    eng.assign(1, PORT)
    reader_for(PORT).on_sample(TouchSample(False, True, 5000, 5000))
    assert out0.calls == [] and out1.monitors == [(0, 0, 1920, 1080)] and out1.calls == [("move", 960, 540)]
    assert eng.config.slots[0].port_id is None and eng.slot_state(1) == "active"


def test_assign_moves_port_and_releases_old_slot():
    eng, out0, out1, _ = two_gun_engine()
    eng.start()
    reader_for(PORT).on_sample(TouchSample(True, True, 5000, 5000))  # slot 0 holds the left button
    eng.assign(1, PORT)
    assert ("mouse", "left", False) in out0.calls
    assert eng.config.slots[0].port_id is None and eng.config.slots[1].port_id == PORT


def test_disconnect_releases_vjoy_button():
    eng, _, out1, _ = two_gun_engine()
    eng.start()
    eng.assign(1, PORT)
    r = reader_for(PORT)
    r.on_sample(TouchSample(True, True, 5000, 5000))
    assert ("joy", 1, True) in out1.calls
    r.on_state("disconnected")
    assert out1.calls[-1] == ("joy", 1, False)


def test_listeners_filter_by_port():
    eng, out0, out1, _ = two_gun_engine(guns=(GUN, GUN_B))
    eng.start()
    eng.assign(1, PORT_B)
    got = []
    eng.set_raw_listener(lambda t, x, y, trig: got.append(x), port=PORT)
    reader_for(PORT).on_sample(TouchSample(False, True, 1111, 5000))
    reader_for(PORT_B).on_sample(TouchSample(False, True, 5000, 5000))
    assert got == [1111] and out0.calls == [] and out1.calls == [("move", 960, 540)]
    keys = []
    eng.set_button_listener(lambda port, b, down: keys.append((port, b)), port=PORT)
    eng.on_key(PORT_B, "A", True)
    eng.on_key(PORT, "A", True)
    assert keys == [(PORT, "A")] and ("joy", 2, True) in out1.calls


def test_poll_calls_output_poll_only_for_assigned_slot_and_close_on_unassign():
    eng, _, out1, _ = two_gun_engine()
    eng.start()
    assert out1.polls == 0
    eng.assign(1, PORT)
    eng.poll_devices()
    assert out1.polls >= 2
    eng.assign(1, None)
    assert out1.closed == 1 and eng.slot_state(1) == "unassigned"


def test_pause_stops_only_aiming():
    """Owner request: pause only stops aiming (cursor / vJoy axes), so buttons can be bound in an emulator."""
    eng, out0, out1, _ = two_gun_engine(guns=(GUN, GUN_B))
    eng.start()
    eng.assign(1, PORT_B)
    eng.config.slots[0].mapping["A"] = Action("key", "0x20")
    eng.config.slots[0].mapping["B"] = Action("offscreen")
    eng.config.slots[1].mapping["B"] = Action("mouse", "right")
    eng.profile_changed(0)
    eng.profile_changed(1)
    eng.set_paused("user", True)
    reader_for(PORT).on_sample(TouchSample(True, True, 5000, 5000))
    eng.on_key(PORT, "A", True)
    eng.on_key(PORT, "B", True)
    # cursor gun: no move and no offscreen shot (it moves the cursor); trigger and keys work
    assert out0.calls == [("mouse", "left", True), ("key", 0x20, True)]
    reader_for(PORT_B).on_sample(TouchSample(True, True, 5000, 5000))
    eng.on_key(PORT_B, "B", True)
    assert out1.calls == [("joy", 1, True), ("mouse", "right", True)]  # vJoy gun: axes frozen, buttons work


def test_pause_keeps_held_joystick_and_keys_and_releases_them_later():
    eng, out0, out1, _ = two_gun_engine(guns=(GUN, GUN_B))
    eng.start()
    eng.assign(1, PORT_B)
    eng.on_key(PORT_B, "A", True)
    eng.set_paused("user", True)
    assert ("joy", 2, False) not in out1.calls
    eng.on_key(PORT_B, "A", False)
    assert out1.calls[-1] == ("joy", 2, False)


def test_unassigned_gun_produces_nothing():
    eng, out0, out1, _ = two_gun_engine(guns=(GUN, GUN_B))
    eng.start()
    reader_for(PORT_B).on_sample(TouchSample(True, True, 5000, 5000))
    eng.on_key(PORT_B, "A", True)
    assert out0.calls == [] and out1.calls == []


# --- final review fixes ------------------------------------------------------------------------
def test_choosing_none_sticks_and_gun_does_not_jump_back_to_slot0():
    eng, out0, _, _ = two_gun_engine()
    eng.start()
    eng.assign(1, PORT)
    eng.assign(1, None)
    eng.poll_devices()
    eng.poll_devices()
    assert eng.config.slots == [eng.config.slots[0], eng.config.slots[1]]
    assert [s.port_id for s in eng.config.slots] == [None, None]
    reader_for(PORT).on_sample(TouchSample(True, True, 5000, 5000))
    assert out0.calls == []


def test_gun_on_new_port_takes_over_slot0_when_its_old_port_is_absent():
    cfg = Config(slots=[Profile(PORT, calibration=SCALE_H, monitor=PRIM), Profile.for_slot(1)])
    eng, out0, _, _ = two_gun_engine(cfg, guns=(GUN_B,))
    eng.start()
    assert eng.config.slots[0].port_id == PORT_B and eng.config.slots[0].calibration == SCALE_H
    reader_for(PORT_B).on_sample(TouchSample(False, True, 5000, 5000))
    assert out0.calls == [("move", 960, 540)]


def test_new_port_does_not_steal_slot0_while_its_gun_is_present():
    cfg = Config(slots=[Profile(PORT), Profile.for_slot(1)])
    eng, _, _, _ = two_gun_engine(cfg, guns=(GUN, GUN_B))
    eng.start()
    assert [s.port_id for s in eng.config.slots] == [PORT, None]


def test_stop_releases_a_slot_that_lost_its_gun():
    eng, out0, _, _ = two_gun_engine()
    eng.start()
    eng.assign(1, PORT)
    eng._dispatch(0, "TRIGGER", True)  # stale sample that raced the reassignment
    assert ("mouse", "left", True) in out0.calls
    eng.stop()
    assert out0.calls[-1] == ("mouse", "left", False)


class BrokenPollOutput(PollingOutput):
    def poll(self):
        raise AttributeError("vJoy build without an export")


def test_output_poll_error_does_not_stop_the_guns():
    out0, out1 = FakeOutput(), BrokenPollOutput()
    eng = Engine(Config(slots=[Profile.for_slot(0), Profile.for_slot(1, port_id=PORT)]), FakeHidHide(),
                 [out0, out1], find=lambda: [GUN], reader_factory=FakeReader, monitors=lambda: [PRIM],
                 vdesk=lambda: (0, 0, 1920, 1080), spawn=lambda fn: fn(), key_driver=lambda p: None)
    eng.start()
    assert eng.status() == {PORT: "active"}


# --- per-tab output select -------------------------------------------------------------------
class RecordingFactory:
    def __init__(self):
        self.made = []

    def __call__(self, spec):
        out = PollingOutput()
        out.spec = spec
        self.made.append(out)
        return out


def engine_with_factory(cfg=None, guns=(GUN,)):
    fac = RecordingFactory()
    eng = Engine(cfg or Config(), FakeHidHide(), output_factory=fac, find=lambda: list(guns),
                 reader_factory=FakeReader, monitors=lambda: [PRIM], vdesk=lambda: (0, 0, 1920, 1080),
                 spawn=lambda fn: fn(), key_driver=lambda p: None)
    return eng, fac


def test_outputs_built_from_config_by_factory():
    eng, fac = engine_with_factory()
    assert [o.spec for o in fac.made] == ["cursor", "vjoy:1"]
    assert eng.output(0).spec == "cursor" and eng.output(1).spec == "vjoy:1"


def test_set_output_moves_cursor_and_swaps():
    eng, fac = engine_with_factory()
    eng.start()
    eng.set_output(1, "cursor")
    assert [s.output for s in eng.config.slots] == ["vjoy:1", "cursor"]
    assert eng.output(0).spec == "vjoy:1" and eng.output(1).spec == "cursor"


def test_swap_releases_and_closes():
    eng, fac = engine_with_factory()
    eng.start()
    old_cursor, old_vjoy = eng.output(0), eng.output(1)
    reader_for(PORT).on_sample(TouchSample(True, True, 5000, 5000))  # slot 0 holds the left button
    eng.set_output(1, "cursor")
    assert ("mouse", "left", False) in old_cursor.calls
    assert old_vjoy.closed == 1 and old_cursor.closed == 1


def test_default_mapping_follows_output():
    eng, _ = engine_with_factory()
    eng.start()
    eng.set_output(0, "vjoy:2")
    assert eng.config.slots[0].mapping["TRIGGER"] == Action("joy", "1")
    eng.set_output(0, "cursor")
    assert eng.config.slots[0].mapping["TRIGGER"] == Action("mouse", "left")


def test_custom_mapping_kept_joy_dropped_on_cursor():
    eng, _ = engine_with_factory()
    eng.start()
    m = eng.config.slots[1].mapping
    m["A"] = Action("key", "0x1B")  # customised -> not the vJoy default any more
    eng.set_output(1, "cursor")
    m = eng.config.slots[1].mapping
    assert m["A"] == Action("key", "0x1B") and m["TRIGGER"] == Action("none") and m["B"] == Action("none")


def test_both_slots_on_vjoy():
    eng, fac = engine_with_factory()
    eng.start()
    eng.set_output(0, "vjoy:2")
    assert [s.output for s in eng.config.slots] == ["vjoy:2", "vjoy:1"]
    assert not any(o.spec == "cursor" for o in (eng.output(0), eng.output(1)))


def test_monitor_for_uses_game_monitor():
    sec = PRIM.__class__(r"\.\DISPLAY9", 1920, 0, 1920, 1080, False)
    cfg = Config(game_monitor=sec)
    out0, out1 = FakeOutput(), FakeOutput()
    eng = Engine(cfg, FakeHidHide(), [out0, out1], find=lambda: [GUN], reader_factory=FakeReader,
                 monitors=lambda: [PRIM, sec], vdesk=lambda: (0, 0, 3840, 1080), spawn=lambda fn: fn(),
                 key_driver=lambda p: None)
    eng.start()
    assert eng.monitor_for(0) == (sec, False) and eng.monitor_for(1) == (sec, False)
    reader_for(PORT).on_sample(TouchSample(False, True, 5000, 5000))
    assert out0.calls == [("move", 2880, 540)]


# --- relative mouse mode ------------------------------------------------------------------------
class RelOutput(FakeOutput):
    def __init__(self):
        super().__init__()
        self.modes = []

    def set_relative(self, relative, scale=1.0):
        self.modes.append((relative, scale))


def rel_engine(cfg=None):
    made = []

    def factory(spec):
        made.append((spec, RelOutput() if spec == "cursor" else PollingOutput()))
        return made[-1][1]

    eng = Engine(cfg or Config(), FakeHidHide(), find=lambda: [GUN], reader_factory=FakeReader,
                 monitors=lambda: [PRIM], vdesk=lambda: (0, 0, 1920, 1080), spawn=lambda fn: fn(),
                 key_driver=lambda p: None, output_factory=factory)
    return eng, made


def test_cursor_output_gets_config_mode_at_start():
    eng, made = rel_engine(Config(cursor_relative=True, relative_scale=2.0))
    assert made[0][0] == "cursor" and made[0][1].modes == [(True, 2.0)]


def test_set_cursor_mode_applies_to_slot_with_cursor_and_saves():
    eng, made = rel_engine()
    changed = []
    eng._on_config_changed = lambda: changed.append(1)
    eng.set_output(1, "cursor")  # swap: the cursor moves to slot 1
    eng.set_cursor_mode(True, 1.5)
    assert eng.output(1).modes[-1] == (True, 1.5)
    assert (eng.config.cursor_relative, eng.config.relative_scale) == (True, 1.5) and changed


def test_set_cursor_mode_releases_held_trigger():
    eng, made = rel_engine()
    eng.start()
    reader_for(PORT).on_sample(TouchSample(True, True, 5000, 5000))
    eng.set_cursor_mode(True, 1.0)
    assert eng.output(0).calls[-1] == ("mouse", "left", False)


def test_swap_gives_new_cursor_output_the_mode():
    eng, made = rel_engine(Config(cursor_relative=True, relative_scale=0.5))
    eng.set_output(1, "cursor")
    assert eng.output(1).modes == [(True, 0.5)]


def test_user_pause_is_remembered_in_config_and_restored_at_start():
    saves = []
    eng, *_ = make_engine()
    eng._on_config_changed = lambda: saves.append(eng.config.cursor_paused)
    assert not eng.is_paused_by("user") and eng.config.cursor_paused is False
    eng.toggle_user_pause()
    assert eng.config.cursor_paused is True and saves == [True]
    eng.set_paused("calibration", True)  # other reasons are not remembered
    assert saves == [True]
    eng.toggle_user_pause()
    assert eng.config.cursor_paused is False and saves == [True, False]
    eng2, *_ = make_engine(Config(cursor_paused=True))
    assert eng2.paused and eng2.is_paused_by("user")


def test_sleep_report_does_not_move_the_cursor_to_the_corner():
    """When the gun's camera sleeps (~20 s still) it sends one (10000, 10000) report: outside its 99-9900 range."""
    cfg = Config(slots=[Profile(PORT, calibration=SCALE_H, monitor=PRIM), Profile.for_slot(1)])
    eng, out, _, _ = make_engine(cfg)
    eng.start()
    reader = FakeReader.instances[-1]
    reader.on_sample(TouchSample(False, True, 5000, 5000))
    reader.on_sample(TouchSample(False, True, 10000, 10000))
    assert out.calls == [("move", 960, 540)] and eng.last_screen(0) == pytest.approx((960, 540))
    reader.on_sample(TouchSample(True, True, 10000, 10000))  # the trigger still works
    assert out.calls[-1] == ("mouse", "left", True)
    reader.on_sample(TouchSample(True, True, 9900, 9900))  # the normal edge value still moves
    assert out.calls[-1] == ("move", 1901, 1069)


def _smoothing_engine(on=True, strength=10):
    p = Profile(PORT, calibration=SCALE_H, monitor=PRIM, smoothing=on, smoothing_strength=strength)
    clock = {"t": 0.0}
    out = FakeOutput()
    eng = Engine(Config(slots=[p, Profile.for_slot(1)]), FakeHidHide(), [out, FakeOutput()], app_paths=[],
                 find=lambda: [GUN], reader_factory=FakeReader, monitors=lambda: [PRIM],
                 vdesk=lambda: (0, 0, 1920, 1080), spawn=lambda fn: fn(), clock=lambda: clock["t"])
    eng.start()
    reader = FakeReader.instances[-1]

    def sample(x, y, dt=0.005, trigger=False):
        clock["t"] += dt
        reader.on_sample(TouchSample(trigger, True, x, y))
    return eng, out, sample


def test_smoothing_off_moves_exactly():
    eng, out, sample = _smoothing_engine(on=False)
    sample(5000, 5000)
    sample(5100, 5000)
    assert out.calls[-1] == ("move", 979, 540)


def test_smoothing_on_damps_a_small_shake():
    eng, out, sample = _smoothing_engine()
    sample(5000, 5000)
    assert out.calls[-1] == ("move", 960, 540)  # first report: no delay
    sample(5100, 5000)
    assert 960 <= out.calls[-1][1] < 970  # raw would be 979


def test_smoothing_starts_fresh_after_pause_and_sleep():
    eng, out, sample = _smoothing_engine()
    for _ in range(10):
        sample(1000, 1000)
    eng.set_paused("user", True)
    sample(8000, 8000)
    eng.set_paused("user", False)
    sample(5000, 5000)
    assert out.calls[-1] == ("move", 960, 540)  # no glide from where it was before the pause
    sample(10000, 10000)  # camera sleep report
    sample(2000, 2000)
    assert out.calls[-1] == ("move", 384, 216)


def test_pause_freezes_the_xbox_pad_stick_but_not_its_buttons():
    from gaime.config import default_mapping
    cfg = Config(slots=[Profile(PORT, calibration=SCALE_H, monitor=PRIM, output="x360:1",
                                mapping=default_mapping("x360:1")), Profile.for_slot(1)])
    out = FakeOutput()
    eng = Engine(cfg, FakeHidHide(), output_factory=lambda spec: out if spec == "x360:1" else FakeOutput(),
                 find=lambda: [GUN], reader_factory=FakeReader, monitors=lambda: [PRIM],
                 vdesk=lambda: (0, 0, 1920, 1080), spawn=lambda fn: fn(), key_driver=lambda p: None)
    eng.start()
    eng.set_paused("user", True)
    FakeReader.instances[-1].on_sample(TouchSample(True, True, 5000, 5000))
    assert out.calls == [("pad", "A", True)]  # no stick move, the trigger still presses A
    assert not eng._blocked(0, "B")  # offscreen shot is a pad button: allowed while paused


class StickOutput(FakeOutput):
    def __init__(self):
        super().__init__()
        self.stick = "left"

    def set_stick(self, side):
        self.stick = side

    def set_velocity(self, on, scale, deadzone):
        self.velocity = (on, scale, deadzone)

    def set_gestures(self, on, pct, window_ms=300):
        self.gestures = (on, pct) if window_ms == 300 else (on, pct, window_ms)


def test_pad_output_gets_the_tabs_stick_at_start_after_a_swap_and_on_change():
    cfg = Config(slots=[Profile(PORT, output="x360:1", pad_stick="left"), Profile.for_slot(1)])
    made = []

    def factory(spec):
        made.append(StickOutput() if spec.startswith("x360") else FakeOutput())
        return made[-1]
    saves = []
    eng = Engine(cfg, FakeHidHide(), output_factory=factory, find=lambda: [GUN], reader_factory=FakeReader,
                 monitors=lambda: [PRIM], vdesk=lambda: (0, 0, 1920, 1080), spawn=lambda fn: fn(),
                 key_driver=lambda p: None, on_config_changed=lambda: saves.append(1))
    assert eng.output(0).stick == "left"
    eng.set_output(1, "x360:1")  # tab 2 takes the pad: it gets tab 2's own stick (default right)
    assert eng.output(1).stick == "right" and cfg.slots[1].output == "x360:1"
    saves.clear()
    eng.set_pad_stick(1, "left")
    assert eng.output(1).stick == "left" and cfg.slots[1].pad_stick == "left" and saves


def test_pad_output_gets_the_tabs_velocity_aiming_at_start_and_on_change():
    cfg = Config(slots=[Profile(PORT, output="x360:1", pad_velocity=True, pad_velocity_scale=2.0, pad_deadzone=25),
                        Profile.for_slot(1)])
    saves = []
    eng = Engine(cfg, FakeHidHide(), output_factory=lambda spec: StickOutput() if spec.startswith("x360") else FakeOutput(),
                 find=lambda: [GUN], reader_factory=FakeReader, monitors=lambda: [PRIM], vdesk=lambda: (0, 0, 1920, 1080),
                 spawn=lambda fn: fn(), key_driver=lambda p: None, on_config_changed=lambda: saves.append(1))
    assert eng.output(0).velocity == (True, 2.0, 25)
    eng.set_pad_velocity(0, False, 1.5, 10)
    assert eng.output(0).velocity == (False, 1.5, 10) and saves
    p = cfg.slots[0]
    assert (p.pad_velocity, p.pad_velocity_scale, p.pad_deadzone) == (False, 1.5, 10)


def test_pad_output_gets_the_tabs_gestures_at_start_and_on_change():
    cfg = Config(slots=[Profile(PORT, output="x360:1", pad_gestures=True, pad_gesture_pct=30), Profile.for_slot(1)])
    saves = []
    eng = Engine(cfg, FakeHidHide(), output_factory=lambda spec: StickOutput() if spec.startswith("x360") else FakeOutput(),
                 find=lambda: [GUN], reader_factory=FakeReader, monitors=lambda: [PRIM], vdesk=lambda: (0, 0, 1920, 1080),
                 spawn=lambda fn: fn(), key_driver=lambda p: None, on_config_changed=lambda: saves.append(1))
    assert eng.output(0).gestures == (True, 30)
    eng.set_pad_gestures(0, False, 50)
    assert eng.output(0).gestures == (False, 50) and saves
    assert (cfg.slots[0].pad_gestures, cfg.slots[0].pad_gesture_pct) == (False, 50)


def test_pad_output_gets_the_tabs_gesture_target_at_start_and_on_change():
    class TargetOutput(FakeOutput):
        def set_gesture_target(self, target):
            self.target = target
    cfg = Config(slots=[Profile(PORT, output="x360:1", pad_gesture_target="dpad"), Profile.for_slot(1)])
    saves = []
    eng = Engine(cfg, FakeHidHide(), output_factory=lambda spec: TargetOutput() if spec.startswith("x360") else FakeOutput(),
                 find=lambda: [GUN], reader_factory=FakeReader, monitors=lambda: [PRIM], vdesk=lambda: (0, 0, 1920, 1080),
                 spawn=lambda fn: fn(), key_driver=lambda p: None, on_config_changed=lambda: saves.append(1))
    assert eng.output(0).target == "dpad"
    eng.set_pad_gesture_target(0, "stick")
    assert eng.output(0).target == "stick" and cfg.slots[0].pad_gesture_target == "stick" and saves


def test_vjoy_output_gets_the_tabs_vjoy_gesture_target_not_the_pads():
    class TargetOutput(FakeOutput):
        def set_gesture_target(self, target):
            self.target = target
    cfg = Config(slots=[Profile(PORT, output="vjoy:1", pad_gesture_target="dpad", vjoy_gesture_target="buttons"),
                        Profile.for_slot(1, output="cursor")])
    eng = Engine(cfg, FakeHidHide(), output_factory=lambda spec: TargetOutput() if spec.startswith("vjoy") else FakeOutput(),
                 find=lambda: [GUN], reader_factory=FakeReader, monitors=lambda: [PRIM], vdesk=lambda: (0, 0, 1920, 1080),
                 spawn=lambda fn: fn(), key_driver=lambda p: None, on_config_changed=lambda: None)
    assert eng.output(0).target == "buttons"
    eng.set_pad_gesture_target(0, "arrows")
    assert eng.output(0).target == "arrows" and cfg.slots[0].vjoy_gesture_target == "arrows"
    assert cfg.slots[0].pad_gesture_target == "dpad"


class GestureOutput(FakeOutput):
    def feed_gestures(self, px, py):
        self.calls.append(("gesture", round(px), round(py)))


def _paused_engine(output_spec):
    from gaime.config import default_mapping
    cfg = Config(slots=[Profile(PORT, calibration=SCALE_H, monitor=PRIM, output=output_spec,
                                mapping=default_mapping(output_spec)), Profile.for_slot(1, output="vjoy:2")])
    out = GestureOutput()
    eng = Engine(cfg, FakeHidHide(), output_factory=lambda spec: out if spec == output_spec else FakeOutput(),
                 find=lambda: [GUN], reader_factory=FakeReader, monitors=lambda: [PRIM],
                 vdesk=lambda: (0, 0, 1920, 1080), spawn=lambda fn: fn(), key_driver=lambda p: None)
    eng.start()
    eng.set_paused("user", True)
    out.calls.clear()
    FakeReader.instances[-1].on_sample(TouchSample(True, False, 5000, 5000))
    return out


def test_pause_keeps_gestures_on_vjoy_and_pad_without_moving_the_aim():
    for spec in ("vjoy:1", "x360:1"):
        out = _paused_engine(spec)
        assert [c[0] for c in out.calls if c[0] in ("gesture", "move")] == ["gesture"]  # gestures fed, no move


def test_pause_stops_gestures_on_the_cursor():
    out = _paused_engine("cursor")
    assert not any(c[0] in ("gesture", "move") for c in out.calls)
