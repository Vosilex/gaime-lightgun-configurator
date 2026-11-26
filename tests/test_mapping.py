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


def test_offscreen_without_move_for_outputs_that_reload_by_button():
    class ReloadOutput(FakeOutput):
        offscreen_needs_move = False
    p = Profile.for_slot(1)
    p.mapping["B"] = Action("offscreen")
    out = ReloadOutput()
    Mapper(p, out, sleep=lambda s: None, offscreen_point=(0, 0)).on_input("B", True)
    assert out.calls == [("fire", True), ("fire", False)]
