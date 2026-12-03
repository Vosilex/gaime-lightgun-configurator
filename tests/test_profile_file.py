import json

import pytest

from gaime import profile_file as pf
from gaime.config import Action, Config, Profile, default_mapping
from gaime.engine import Engine
from tests.fakes import GUN, PORT, PRIM, FakeHidHide, FakeOutput, FakeReader


def game_profile():
    p = Profile(PORT, output="x360:1", mapping={**default_mapping("x360:1"), "B": Action("pad", "LB"),
                                                "COIN": Action("key", "20")},
                turbo=["A"], turbo_hz=12, offscreen_hold_ms=80, smoothing=True, smoothing_strength=7,
                pad_stick="left", pad_velocity=True, pad_velocity_scale=2.5, pad_deadzone=30,
                pad_gestures=True, pad_gesture_pct=25)
    return p


def test_export_holds_the_game_settings_not_the_machine_ones():
    d = pf.export(game_profile(), Config())
    assert d["gaime_profile"] == 1 and d["output"] == "x360"
    assert d["mapping"]["B"] == {"kind": "pad", "value": "LB"} and d["turbo"] == ["A"] and d["pad_deadzone"] == 30
    for machine in ("port_id", "calibration", "calibrations", "monitor", "name"):
        assert machine not in d


def test_write_read_resolve_roundtrip(tmp_path):
    path = tmp_path / "blue estate.json"
    pf.write(path, pf.export(game_profile(), Config()))
    loaded = pf.read(path)
    fields, dropped = pf.resolve(loaded, "x360:2", 1)
    assert dropped == 0
    for k, v in fields.items():
        assert v == getattr(game_profile(), k), k


def test_actions_the_output_cannot_do_are_dropped_and_counted(tmp_path):
    path = tmp_path / "p.json"
    pf.write(path, pf.export(game_profile(), Config()))
    fields, dropped = pf.resolve(pf.read(path), "cursor", 0)
    assert fields["mapping"]["B"] == Action("none") and fields["mapping"]["COIN"] == Action("key", "20")
    assert dropped == sum(1 for a in game_profile().mapping.values() if a.kind == "pad")


@pytest.mark.parametrize("content", ["not json", "[]", json.dumps({"mapping": {}}), json.dumps({"gaime_profile": 99})])
def test_other_files_are_refused(tmp_path, content):
    path = tmp_path / "x.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(pf.ProfileFileError):
        pf.read(path)


def test_missing_file_is_an_error(tmp_path):
    with pytest.raises(pf.ProfileFileError):
        pf.read(tmp_path / "nope.json")


def test_bad_values_are_validated(tmp_path):
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"gaime_profile": 1, "output": "laser", "turbo_hz": 999, "pad_deadzone": "x",
                                "mapping": {"A": {"kind": "mouse", "value": "nose"}}}), encoding="utf-8")
    loaded = pf.read(path)
    assert loaded.kind is None  # unknown output: the tab keeps its own
    fields, _ = pf.resolve(loaded, "cursor", 0)
    assert fields["mapping"]["A"] == Action("none") and fields["pad_deadzone"] == 20 and fields["turbo_hz"] <= 30


def test_pick_output_keeps_the_tabs_device_and_avoids_the_other_tabs():
    slots = [Profile(output="x360:1"), Profile(output="vjoy:3")]
    assert pf.pick_output("x360", 0, slots, True) == "x360:1"  # same kind: own device
    assert pf.pick_output("x360", 1, slots, True) == "x360:2"  # pad 1 belongs to the other tab
    assert pf.pick_output("vjoy", 0, slots, True) == "vjoy:1"
    assert pf.pick_output("cursor", 1, slots, True) == "cursor"
    assert pf.pick_output("x360", 1, slots, False) is None  # no ViGEmBus: keep the output


class PadOutput(FakeOutput):
    def set_stick(self, side):
        self.stick = side

    def set_velocity(self, on, scale, deadzone):
        self.velocity = (on, scale, deadzone)

    def set_gestures(self, on, pct, window_ms=300):
        self.gestures = (on, pct) if window_ms == 300 else (on, pct, window_ms)


def engine(cfg):
    saves = []
    eng = Engine(cfg, FakeHidHide(), output_factory=lambda spec: PadOutput() if spec.startswith("x360") else FakeOutput(),
                 find=lambda: [GUN], reader_factory=FakeReader, monitors=lambda: [PRIM], vdesk=lambda: (0, 0, 1920, 1080),
                 spawn=lambda fn: fn(), key_driver=lambda p: None, on_config_changed=lambda: saves.append(1))
    return eng, saves


def test_engine_applies_a_profile_file_at_once(tmp_path):
    path = tmp_path / "p.json"
    pf.write(path, pf.export(game_profile(), Config()))
    cfg = Config(slots=[Profile(PORT), Profile.for_slot(1)])
    eng, saves = engine(cfg)
    result = eng.apply_profile_file(0, pf.read(path), pads_available=True)
    p = cfg.slots[0]
    assert result == {"output": "x360:1", "pad_missing": False, "dropped": 0} and saves
    assert p.output == "x360:1" and p.mapping["B"] == Action("pad", "LB") and p.turbo == ["A"]
    assert eng.output(0).velocity == (True, 2.5, 30) and eng.output(0).gestures == (True, 25)
    assert eng.output(0).stick == "left" and p.smoothing_strength == 7 and p.port_id == PORT


def test_engine_keeps_the_output_without_vigem_and_applies_the_rest(tmp_path):
    path = tmp_path / "p.json"
    pf.write(path, pf.export(game_profile(), Config()))
    cfg = Config(slots=[Profile(PORT), Profile.for_slot(1)])
    eng, _ = engine(cfg)
    result = eng.apply_profile_file(0, pf.read(path), pads_available=False)
    assert result["pad_missing"] and cfg.slots[0].output == "cursor" and result["dropped"] > 0
    assert cfg.slots[0].mapping["COIN"] == Action("key", "20") and cfg.slots[0].offscreen_hold_ms == 80


def test_cursor_profile_sets_the_relative_mouse(tmp_path):
    path = tmp_path / "p.json"
    pf.write(path, pf.export(Profile(), Config(cursor_relative=True, relative_scale=2.0)))
    cfg = Config(slots=[Profile(PORT, output="x360:1"), Profile.for_slot(1)])
    eng, _ = engine(cfg)
    eng.apply_profile_file(0, pf.read(path), pads_available=True)
    assert cfg.slots[0].output == "cursor" and cfg.cursor_relative and cfg.relative_scale == 2.0
