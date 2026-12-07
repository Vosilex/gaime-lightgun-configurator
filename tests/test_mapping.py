from gaime.config import Action, Profile
from gaime.mapping import Mapper
from tests.fakes import FakeOutput


def test_trigger_maps_to_left_click():
    out = FakeOutput()
    m = Mapper(Profile("p"), out)
    m.on_input("TRIGGER", True)
    m.on_input("TRIGGER", False)
    assert out.calls == [("mouse", "left", True), ("mouse", "left", False)]


def test_key_action_and_none():
    p = Profile("p")
    p.mapping["A"] = Action("key", "0x1B")
    out = FakeOutput()
    m = Mapper(p, out)
    m.on_input("A", True)
    m.on_input("A", False)
    m.on_input("B", True)
    assert out.calls == [("key", 0x1B, True), ("key", 0x1B, False)]


def test_offscreen_shot_sequence():
    p = Profile("p")
    p.mapping["B"] = Action("offscreen")
    out, events = FakeOutput(), []
    m = Mapper(p, out, sleep=lambda s: events.append(("sleep", s)),
               begin_offscreen=lambda: events.append("begin"), end_offscreen=lambda: events.append("end"),
               offscreen_point=(0, 0))
    m.on_input("B", True)
    m.on_input("B", False)
    assert events == ["begin", ("sleep", 0.05), ("sleep", 0.03), "end"]
    assert out.calls == [("move", 0, 0), ("fire", True), ("fire", False)]


def test_offscreen_uses_profile_timings():
    p = Profile("p", offscreen_hold_ms=80, offscreen_settle_ms=10)
    p.mapping["PAUSE"] = Action("offscreen")
    sleeps = []
    Mapper(p, FakeOutput(), sleep=sleeps.append).on_input("PAUSE", True)
    assert sleeps == [0.08, 0.01]


def test_overlapping_offscreen_shots_are_dropped():
    p = Profile("p")
    p.mapping["B"] = Action("offscreen")
    out, events = FakeOutput(), []
    holder = {}

    def begin():
        events.append("begin")
        holder["m"].on_input("B", True)  # second press while the first shot runs

    m = Mapper(p, out, sleep=lambda s: None, begin_offscreen=begin, end_offscreen=lambda: events.append("end"))
    holder["m"] = m
    m.on_input("B", True)
    assert events == ["begin", "end"]


def test_release_all_sends_up_for_held_outputs():
    p = Profile("p")
    p.mapping["A"] = Action("key", "0x1B")
    out = FakeOutput()
    m = Mapper(p, out)
    m.on_input("TRIGGER", True)
    m.on_input("A", True)
    m.release_all()
    assert ("mouse", "left", False) in out.calls and ("key", 0x1B, False) in out.calls
    out.calls.clear()
    m.release_all()
    assert out.calls == []


def test_pause_action_toggles_on_press_only():
    p = Profile("p")
    p.mapping["PAUSE"] = Action("pause")
    toggles = []
    m = Mapper(p, FakeOutput(), toggle_pause=lambda: toggles.append(1))
    m.on_input("PAUSE", True)
    m.on_input("PAUSE", False)
    assert toggles == [1]


# --- joystick buttons (two guns / vJoy) --------------------------------------------------
def test_joy_action_presses_and_releases():
    p = Profile.for_slot(1)
    out = FakeOutput()
    m = Mapper(p, out)
    m.on_input("A", True)
    m.on_input("A", False)
    assert out.calls == [("joy", 2, True), ("joy", 2, False)]


def test_release_all_releases_joy():
    out = FakeOutput()
    m = Mapper(Profile.for_slot(1), out)
    m.on_input("TRIGGER", True)
    m.release_all()
    assert out.calls == [("joy", 1, True), ("joy", 1, False)]


def test_offscreen_uses_offscreen_fire():
    p = Profile.for_slot(1)
    p.mapping["B"] = Action("offscreen")
    out = FakeOutput()
    Mapper(p, out, sleep=lambda s: None, offscreen_point=(0, 0)).on_input("B", True)
    assert out.calls == [("move", 0, 0), ("fire", True), ("fire", False)]


def test_offscreen_does_nothing_on_outputs_without_an_offscreen_shot():
    class JoystickOutput(FakeOutput):
        offscreen_fire = property(lambda self: (_ for _ in ()).throw(AttributeError))  # like vJoy / the pad
    p = Profile.for_slot(1)
    p.mapping["B"] = Action("offscreen")
    out = JoystickOutput()
    Mapper(p, out, sleep=lambda s: None, offscreen_point=(0, 0)).on_input("B", True)
    assert out.calls == []


import threading  # noqa: E402
import time  # noqa: E402


def _turbo_mapper(action=Action("mouse", "left"), hz=15):
    p = Profile("p")
    p.mapping["TRIGGER"] = action
    p.turbo, p.turbo_hz = ["TRIGGER"], hz
    out = FakeOutput()
    waits = []

    def wait(ev: threading.Event, seconds: float) -> bool:
        waits.append(seconds)
        return ev.wait(0.001)
    return Mapper(p, out, turbo_wait=wait), out, waits


def _until(cond, timeout=2.0):
    end = time.monotonic() + timeout
    while not cond() and time.monotonic() < end:
        time.sleep(0.001)
    return cond()


def _alternates(calls, out):
    return all(c[:2] == out for c in calls) and [c[2] for c in calls] == [i % 2 == 0 for i in range(len(calls))]


def test_turbo_repeats_while_held_and_ends_released():
    m, out, waits = _turbo_mapper()
    m.on_input("TRIGGER", True)
    assert out.calls[0] == ("mouse", "left", True)  # first press is immediate
    assert _until(lambda: len(out.calls) >= 7)
    m.on_input("TRIGGER", False)
    calls = list(out.calls)
    assert _alternates(calls, ("mouse", "left")) and calls[-1][2] is False
    assert waits and all(abs(w - 1 / 30) < 1e-9 for w in waits)  # 15 Hz: half a period down, half up
    time.sleep(0.02)
    assert out.calls == calls  # nothing after release


def test_turbo_works_for_keys_and_joystick_buttons():
    for action, out_id in ((Action("key", "0x20"), ("key", 0x20)), (Action("joy", "3"), ("joy", 3))):
        m, out, _ = _turbo_mapper(action)
        m.on_input("TRIGGER", True)
        assert _until(lambda: len(out.calls) >= 4)
        m.on_input("TRIGGER", False)
        assert _alternates(out.calls, out_id) and out.calls[-1][2] is False


def test_turbo_ignored_for_pause_offscreen_and_none():
    m, out, waits = _turbo_mapper(Action("pause"))
    toggles = []
    m._toggle_pause = lambda: toggles.append(1)
    m.on_input("TRIGGER", True)
    time.sleep(0.02)
    m.on_input("TRIGGER", False)
    assert toggles == [1] and waits == []
    m, out, waits = _turbo_mapper(Action("none"))
    m.on_input("TRIGGER", True)
    time.sleep(0.02)
    assert out.calls == [] and waits == []


def test_release_all_stops_turbo():
    m, out, _ = _turbo_mapper()
    m.on_input("TRIGGER", True)
    assert _until(lambda: len(out.calls) >= 3)
    m.release_all()
    calls = list(out.calls)
    assert calls[-1][2] is False and _alternates(calls, ("mouse", "left"))
    time.sleep(0.02)
    assert out.calls == calls
    m.on_input("TRIGGER", False)  # the late button-up sends nothing more
    assert out.calls == calls


def test_pad_action_presses_and_releases_and_turbo_repeats():
    p = Profile("p")
    p.mapping["TRIGGER"] = Action("pad", "RT")
    out = FakeOutput()
    m = Mapper(p, out)
    m.on_input("TRIGGER", True)
    m.on_input("TRIGGER", False)
    assert out.calls == [("pad", "RT", True), ("pad", "RT", False)]
    m2, out2, _ = _turbo_mapper(Action("pad", "A"))
    m2.on_input("TRIGGER", True)
    assert _until(lambda: len(out2.calls) >= 4)
    m2.on_input("TRIGGER", False)
    assert _alternates(out2.calls, ("pad", "A")) and out2.calls[-1][2] is False
