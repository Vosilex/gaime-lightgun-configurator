import json

from gaime.config import Action, Config, Profile, load, save
from gaime.geometry import Monitor

PORT = "USB\\VID_2E2C&PID_0631\\5&376ABA2D&0&3"


def test_profile_default_mapping():
    p = Profile.for_slot(0)
    assert p.port_id is None and p.name == "Pistolet 1"
    assert p.mapping["TRIGGER"] == Action("mouse", "left")
    assert all(p.mapping[k] == Action("none") for k in ("A", "B", "COIN", "PAUSE"))
    assert (p.offscreen_hold_ms, p.offscreen_settle_ms) == (50, 30)


def test_new_config_has_two_slots_with_defaults():
    cfg = Config()
    assert len(cfg.slots) == 2 and all(s.port_id is None for s in cfg.slots)
    assert cfg.slots[0].mapping["TRIGGER"] == Action("mouse", "left")
    assert cfg.slots[1].name == "Pistolet 2"
    assert [cfg.slots[1].mapping[k] for k in ("TRIGGER", "A", "B", "COIN", "PAUSE")] == \
        [Action("joy", str(n)) for n in range(1, 6)]


def test_slots_roundtrip_and_slot_for_port(tmp_path):
    mon = Monitor("\\\\.\\DISPLAY1", 0, 0, 1920, 1080, True)
    p = Profile.for_slot(1, port_id=PORT)
    store_calibration(p, mon, [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    p.mapping["A"] = Action("key", "0x1B")
    p.mapping["B"] = Action("pause")
    cfg = Config(slots=[Profile.for_slot(0), p], autostart=True)
    apply_game_monitor(cfg, mon)
    path = tmp_path / "config.json"
    save(cfg, path)
    loaded = load(path)
    assert loaded == cfg
    assert loaded.slot_for_port(PORT) == 1 and loaded.slot_for_port("nope") is None


def test_migrates_old_profiles_to_slot0(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"profiles": [{"port_id": "USB\\X", "calibration": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
                                           "monitor": {"device": "D1", "x": 0, "y": 0, "w": 1920, "h": 1080,
                                                       "primary": True},
                                           "mapping": {"A": {"kind": "key", "value": "0x1B"}}}]}))
    cfg = load(p)
    assert cfg.slots[0].port_id == "USB\\X" and cfg.slots[0].calibration is not None
    assert cfg.slots[0].mapping["A"] == Action("key", "0x1B")
    assert cfg.slots[0].mapping["TRIGGER"] == Action("mouse", "left")
    assert cfg.slots[1].port_id is None and cfg.slots[1].mapping["TRIGGER"] == Action("joy", "1")


def test_joy_validation(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"slots": [
        {"port_id": None, "mapping": {"A": {"kind": "joy", "value": "2"}}},
        {"port_id": None, "mapping": {"A": {"kind": "joy", "value": "3"}, "B": {"kind": "joy", "value": "9"}}},
    ]}))
    cfg = load(p)
    assert cfg.slots[0].mapping["A"] == Action("none")
    assert cfg.slots[1].mapping["A"] == Action("joy", "3") and cfg.slots[1].mapping["B"] == Action("none")


def test_load_missing_returns_defaults(tmp_path):
    assert load(tmp_path / "nope.json") == Config()


def test_load_corrupt_config_backs_up_and_defaults(tmp_path):
    p = tmp_path / "config.json"
    p.write_text("{not json")
    assert load(p) == Config() and (tmp_path / "config.json.bad").exists()


def test_load_non_object_json_backs_up_and_defaults(tmp_path):
    p = tmp_path / "config.json"
    p.write_text("[]")
    assert load(p) == Config() and (tmp_path / "config.json.bad").exists()


def test_load_drops_invalid_values(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"profiles": [{"port_id": "x", "calibration": [[1, 2]],
                                           "mapping": {"A": {"kind": "mouse", "value": "foo"},
                                                       "B": {"kind": "key", "value": "zz"},
                                                       "COIN": {"kind": "key", "value": "0x1B"}}}]}))
    prof = load(p).slots[0]
    assert prof.calibration is None
    assert prof.mapping["A"] == Action("none") and prof.mapping["B"] == Action("none")
    assert prof.mapping["COIN"] == Action("key", "0x1B")


def test_pause_action_roundtrip(tmp_path):
    cfg = Config()
    cfg.slots[0].mapping["PAUSE"] = Action("pause")
    path = tmp_path / "config.json"
    save(cfg, path)
    assert load(path).slots[0].mapping["PAUSE"] == Action("pause")


def test_notifications_flag_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    assert Config().notifications is True
    save(Config(notifications=False), path)
    assert load(path).notifications is False


def test_migration_prefers_the_calibrated_profile(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"profiles": [{"port_id": r"USB\OLD"},
                                          {"port_id": r"USB\CAL", "calibration": [[1, 0, 0], [0, 1, 0], [0, 0, 1]]},
                                          {"port_id": r"USB\LAST"}]}))
    assert load(p).slots[0].port_id == r"USB\CAL"
    p.write_text(json.dumps({"profiles": [{"port_id": r"USB\A"}, {"port_id": r"USB\B"}]}))
    assert load(p).slots[0].port_id == r"USB\B"


def test_last_tab_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    assert Config().last_tab == 0
    save(Config(last_tab=2), path)
    assert load(path).last_tab == 2
    path.write_text('{"slots": [], "last_tab": "x"}')
    assert load(path).last_tab == 0


# --- per-tab output ---------------------------------------------------------------------------
def test_missing_output_defaults_by_slot(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"slots": [{"port_id": None, "mapping": {"A": {"kind": "key", "value": "0x1B"}}},
                                       {"port_id": None}]}))
    cfg = load(p)
    assert [s.output for s in cfg.slots] == ["cursor", "vjoy:1"]
    assert cfg.slots[0].mapping["A"] == Action("key", "0x1B")


def test_duplicate_output_gets_first_free(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"slots": [{"output": "cursor"}, {"output": "cursor"}]}))
    assert [s.output for s in load(p).slots] == ["cursor", "vjoy:1"]
    p.write_text(json.dumps({"slots": [{"output": "vjoy:1"}, {"output": "vjoy:1"}]}))
    assert [s.output for s in load(p).slots] == ["vjoy:1", "cursor"]


def test_output_roundtrip_and_invalid(tmp_path):
    path = tmp_path / "config.json"
    cfg = Config(slots=[Profile.for_slot(0, output="vjoy:3"), Profile.for_slot(1, output="cursor")])
    save(cfg, path)
    assert [s.output for s in load(path).slots] == ["vjoy:3", "cursor"]
    path.write_text(json.dumps({"slots": [{"output": "vjoy:99"}, {"output": "x"}]}))
    assert [s.output for s in load(path).slots] == ["cursor", "vjoy:1"]


def test_joy_actions_follow_output(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"slots": [{"output": "vjoy:2", "mapping": {"A": {"kind": "joy", "value": "3"}}},
                                       {"output": "cursor", "mapping": {"A": {"kind": "joy", "value": "3"}}}]}))
    cfg = load(p)
    assert cfg.slots[0].mapping["A"] == Action("joy", "3") and cfg.slots[1].mapping["A"] == Action("none")


def test_output_helpers():
    from gaime.config import default_mapping, default_output, is_vjoy, vjoy_device
    assert default_output(0) == "cursor" and default_output(1) == "vjoy:1"
    assert is_vjoy("vjoy:2") and not is_vjoy("cursor") and vjoy_device("vjoy:2") == 2 and vjoy_device("cursor") is None
    assert default_mapping("vjoy:4")["TRIGGER"] == Action("joy", "1")
    assert default_mapping("cursor")["TRIGGER"] == Action("mouse", "left")
    assert Profile.for_slot(0, output="vjoy:1").mapping["TRIGGER"] == Action("joy", "1")


def test_dedupe_moves_the_default_mapping_with_the_output(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"slots": [{"output": "cursor"}, {"output": "cursor"}]}))
    assert load(p).slots[1].mapping["TRIGGER"] == Action("joy", "1")
    p.write_text(json.dumps({"slots": [{"output": "vjoy:1"}, {"output": "vjoy:1"}]}))
    assert load(p).slots[1].mapping["TRIGGER"] == Action("mouse", "left")


# --- shared game monitor + per-monitor calibrations ---------------------------------------------
from gaime.config import CalibrationEntry, active_calibration, apply_game_monitor, store_calibration  # noqa: E402

MON1 = Monitor(r"\.\DISPLAY1", 0, 0, 1920, 1080, True)
MON2 = Monitor(r"\.\DISPLAY2", 1920, 0, 2560, 1440, False)
H1 = [[0.192, 0.0, 0.0], [0.0, 0.108, 0.0], [0.0, 0.0, 1.0]]
H2 = [[0.256, 0.0, 1920.0], [0.0, 0.144, 0.0], [0.0, 0.0, 1.0]]


def test_migration_builds_entries_and_game_monitor(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"slots": [
        {"output": "cursor", "calibration": H1, "monitor": MON1.__dict__},
        {"output": "vjoy:1", "calibration": H2, "monitor": MON2.__dict__}]}))
    cfg = load(p)
    assert cfg.game_monitor == MON1
    assert cfg.slots[0].calibrations == [CalibrationEntry(MON1, H1)] and cfg.slots[0].calibration == H1
    assert cfg.slots[1].calibrations == [CalibrationEntry(MON2, H2)]
    assert cfg.slots[1].calibration_transferred and cfg.slots[1].monitor == MON1


def test_switching_back_restores_exact_calibration():
    cfg = Config()
    p = cfg.slots[0]
    apply_game_monitor(cfg, MON1)
    store_calibration(p, MON1, H1)
    apply_game_monitor(cfg, MON2)
    store_calibration(p, MON2, H2)
    apply_game_monitor(cfg, MON1)
    assert p.calibration == H1 and p.monitor == MON1 and not p.calibration_transferred


def test_resolution_change_means_no_match():
    entries = [CalibrationEntry(MON1, H1)]
    bigger = Monitor(MON1.device, 0, 0, 2560, 1440, True)
    h, transferred = active_calibration(entries, bigger)
    assert transferred and h != H1
    assert active_calibration(entries, MON1) == (H1, False)
    assert active_calibration([], MON1) == (None, False)


def test_store_calibration_replaces_entry_for_monitor():
    p = Config().slots[0]
    store_calibration(p, MON1, H1)
    store_calibration(p, MON2, H2)
    store_calibration(p, MON1, H2)
    assert [e.monitor for e in p.calibrations] == [MON2, MON1] and p.calibrations[-1].h == H2


def test_calibrations_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    cfg = Config()
    store_calibration(cfg.slots[0], MON1, H1)
    store_calibration(cfg.slots[0], MON2, H2)
    apply_game_monitor(cfg, MON2)
    save(cfg, path)
    loaded = load(path)
    assert loaded.game_monitor == MON2 and loaded.slots[0].calibrations == cfg.slots[0].calibrations
    assert loaded.slots[0].calibration == H2


def test_moved_monitor_reuses_its_calibration_shifted():
    from gaime.calibration import apply_homography
    at_right = Monitor(r"\.\DISPLAY9", 1920, 0, 1920, 1080, False)
    at_left = Monitor(r"\.\DISPLAY9", -1920, 0, 1920, 1080, False)
    h = [[0.192, 0.0, 1920.0], [0.0, 0.108, 0.0], [0.0, 0.0, 1.0]]
    moved, transferred = active_calibration([CalibrationEntry(at_right, h)], at_left)
    x, y = apply_homography(moved, 5000, 5000)
    assert not transferred and abs(x - (-1920 + 960)) < 1e-6 and abs(y - 540) < 1e-6


def test_migration_game_monitor_from_slot0_even_without_calibration(tmp_path):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"slots": [
        {"output": "cursor", "calibration": None, "monitor": MON2.__dict__},
        {"output": "vjoy:1", "calibration": H1, "monitor": MON1.__dict__}]}))
    assert load(p).game_monitor == MON2


def test_relative_mouse_settings_roundtrip_and_validation(tmp_path):
    path = tmp_path / "c.json"
    assert (load(path).cursor_relative, load(path).relative_scale) == (False, 1.0)
    save(Config(cursor_relative=True, relative_scale=1.7), path)
    cfg = load(path)
    assert (cfg.cursor_relative, cfg.relative_scale) == (True, 1.7)
    path.write_text(json.dumps({"cursor_relative": "yes", "relative_scale": 99}), encoding="utf-8")
    assert (load(path).cursor_relative, load(path).relative_scale) == (False, 5.0)
    path.write_text(json.dumps({"relative_scale": "x"}), encoding="utf-8")
    assert load(path).relative_scale == 1.0
    path.write_text(json.dumps({"relative_scale": -3}), encoding="utf-8")
    assert load(path).relative_scale == 0.1


def test_turbo_settings_roundtrip_and_validation(tmp_path):
    path = tmp_path / "c.json"
    save(Config(), path)
    p = load(path).slots[0]
    assert (p.turbo, p.turbo_hz) == ([], 15)
    cfg = Config()
    cfg.slots[0].turbo, cfg.slots[0].turbo_hz = ["TRIGGER", "B"], 20
    save(cfg, path)
    p = load(path).slots[0]
    assert (p.turbo, p.turbo_hz) == (["TRIGGER", "B"], 20)
    path.write_text(json.dumps({"slots": [{"turbo": ["TRIGGER", "X", 5, "TRIGGER"], "turbo_hz": 99},
                                          {"turbo": "A", "turbo_hz": "fast"}]}), encoding="utf-8")
    a, b = load(path).slots
    assert (a.turbo, a.turbo_hz) == (["TRIGGER"], 30)
    assert (b.turbo, b.turbo_hz) == ([], 15)


def test_cursor_paused_roundtrip(tmp_path):
    path = tmp_path / "c.json"
    save(Config(), path)
    assert load(path).cursor_paused is False
    save(Config(cursor_paused=True), path)
    assert load(path).cursor_paused is True
    path.write_text(json.dumps({"cursor_paused": "yes"}), encoding="utf-8")
    assert load(path).cursor_paused is False


def test_camera_resolution_roundtrip_and_validation(tmp_path):
    path = tmp_path / "c.json"
    save(Config(), path)
    assert load(path).camera_resolution == [640, 360]
    save(Config(camera_resolution=[1280, 720]), path)
    assert load(path).camera_resolution == [1280, 720]
    for bad in ("1280x720", [1280], [0, 720], [True, 2], [1280, "720"], None):
        path.write_text(json.dumps({"camera_resolution": bad}), encoding="utf-8")
        assert load(path).camera_resolution == [640, 360], bad


def test_smoothing_settings_roundtrip_and_validation(tmp_path):
    path = tmp_path / "c.json"
    save(Config(), path)
    p = load(path).slots[0]
    assert (p.smoothing, p.smoothing_strength) == (False, 5)
    cfg = Config()
    cfg.slots[1].smoothing, cfg.slots[1].smoothing_strength = True, 8
    save(cfg, path)
    assert [(s.smoothing, s.smoothing_strength) for s in load(path).slots] == [(False, 5), (True, 8)]
    path.write_text(json.dumps({"slots": [{"smoothing": "yes", "smoothing_strength": 99},
                                          {"smoothing": True, "smoothing_strength": "x"}]}), encoding="utf-8")
    a, b = load(path).slots
    assert (a.smoothing, a.smoothing_strength) == (False, 10) and (b.smoothing, b.smoothing_strength) == (True, 5)


def test_xbox_pad_outputs_and_mapping(tmp_path):
    from gaime.config import (all_outputs, default_mapping, is_joystick, is_x360, mapping_for_output,
                              valid_output, x360_pad)
    assert is_x360("x360:2") and x360_pad("x360:2") == 2 and x360_pad("x360:9") is None and x360_pad("vjoy:1") is None
    assert valid_output("x360:1") and not valid_output("x360:0") and "x360:1" in all_outputs()
    assert is_joystick("x360:1") and is_joystick("vjoy:3") and not is_joystick("cursor")
    m = default_mapping("x360:1")
    assert [m[n] for n in ("TRIGGER", "A", "B", "COIN", "PAUSE")] == [
        Action("pad", "A"), Action("pad", "B"), Action("pad", "X"), Action("pad", "BACK"), Action("pad", "START")]
    custom = dict(m, TRIGGER=Action("pad", "RT"), A=Action("key", "0x20"))
    assert mapping_for_output(custom, "x360:1", "vjoy:1")["TRIGGER"] == Action("none")  # no pad buttons on vJoy
    assert mapping_for_output(custom, "x360:1", "cursor")["A"] == Action("key", "0x20")
    joy = dict(default_mapping("vjoy:1"), A=Action("key", "0x20"))
    assert mapping_for_output(joy, "vjoy:1", "x360:1")["TRIGGER"] == Action("none")
    path = tmp_path / "c.json"
    cfg = Config()
    cfg.slots[1].output, cfg.slots[1].mapping = "x360:1", dict(custom)
    save(cfg, path)
    p = load(path).slots[1]
    assert p.output == "x360:1" and p.mapping == custom
    path.write_text(json.dumps({"slots": [{"output": "cursor", "mapping": {"TRIGGER": {"kind": "pad", "value": "A"}}},
                                          {"output": "x360:1", "mapping": {"A": {"kind": "pad", "value": "Y"}}}]}),
                    encoding="utf-8")
    a, b = load(path).slots
    assert a.mapping["TRIGGER"] == Action("none")  # pad button on the cursor: dropped
    assert b.mapping["A"] == Action("pad", "Y")  # Y is an ordinary pad button


def test_pad_stick_roundtrip_and_validation(tmp_path):
    path = tmp_path / "c.json"
    save(Config(), path)
    assert [s.pad_stick for s in load(path).slots] == ["right", "right"]
    cfg = Config()
    cfg.slots[0].pad_stick = "left"
    save(cfg, path)
    assert load(path).slots[0].pad_stick == "left"
    path.write_text(json.dumps({"slots": [{"pad_stick": "up"}]}), encoding="utf-8")
    assert load(path).slots[0].pad_stick == "right"


def test_pad_velocity_roundtrip_and_validation(tmp_path):
    path = tmp_path / "c.json"
    save(Config(), path)
    s = load(path).slots[0]
    assert (s.pad_velocity, s.pad_velocity_scale, s.pad_deadzone) == (False, 1.0, 20)
    cfg = Config()
    cfg.slots[0].pad_velocity, cfg.slots[0].pad_velocity_scale, cfg.slots[0].pad_deadzone = True, 2.5, 35
    save(cfg, path)
    s = load(path).slots[0]
    assert (s.pad_velocity, s.pad_velocity_scale, s.pad_deadzone) == (True, 2.5, 35)
    path.write_text(json.dumps({"slots": [{"pad_velocity": "yes", "pad_velocity_scale": 99, "pad_deadzone": -5}]}),
                    encoding="utf-8")
    s = load(path).slots[0]
    assert (s.pad_velocity, s.pad_velocity_scale, s.pad_deadzone) == (False, 5.0, 0)
    path.write_text(json.dumps({"slots": [{"pad_velocity_scale": "x", "pad_deadzone": 300}]}), encoding="utf-8")
    s = load(path).slots[0]
    assert (s.pad_velocity_scale, s.pad_deadzone) == (1.0, 40)


def test_pad_gestures_roundtrip_and_validation(tmp_path):
    path = tmp_path / "c.json"
    save(Config(), path)
    s = load(path).slots[0]
    assert (s.pad_gestures, s.pad_gesture_pct) == (False, 40)
    cfg = Config()
    cfg.slots[0].pad_gestures, cfg.slots[0].pad_gesture_pct = True, 25
    save(cfg, path)
    s = load(path).slots[0]
    assert (s.pad_gestures, s.pad_gesture_pct) == (True, 25)
    path.write_text(json.dumps({"slots": [{"pad_gestures": 1, "pad_gesture_pct": 5}]}), encoding="utf-8")
    s = load(path).slots[0]
    assert (s.pad_gestures, s.pad_gesture_pct) == (False, 10)
    path.write_text(json.dumps({"slots": [{"pad_gesture_pct": "x"}, {"pad_gesture_pct": 150}]}), encoding="utf-8")
    assert [s.pad_gesture_pct for s in load(path).slots] == [40, 90]


def test_start_minimized_roundtrip(tmp_path):
    path = tmp_path / "c.json"
    save(Config(), path)
    assert load(path).start_minimized is False
    save(Config(start_minimized=True), path)
    assert load(path).start_minimized is True
    path.write_text(json.dumps({"start_minimized": "yes"}), encoding="utf-8")
    assert load(path).start_minimized is False


def _calibrated():
    from gaime.config import store_calibration
    from gaime.geometry import Monitor
    cfg = Config()
    store_calibration(cfg.slots[0], Monitor("DISPLAY1", 0, 0, 1920, 1080, True), [[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]])
    return cfg


def test_zeroed_config_after_a_crash_falls_back_to_the_previous_save(tmp_path):
    p = tmp_path / "config.json"
    save(_calibrated(), p)
    cfg2 = _calibrated()
    cfg2.language = "en"
    save(cfg2, p)  # the first save becomes .bak
    assert (tmp_path / "config.json.bak").exists()
    p.write_bytes(b"\x00" * 5412)  # what a power loss left behind
    loaded = load(p)
    assert loaded.slots[0].calibration is not None and loaded.language is None  # the previous save
    assert (tmp_path / "config.json.bad").read_bytes() == b"\x00" * 5412


def test_broken_config_and_backup_give_defaults(tmp_path):
    p = tmp_path / "config.json"
    p.write_bytes(b"\xff\xfe garbage")
    (tmp_path / "config.json.bak").write_text("[]", encoding="utf-8")
    assert load(p) == Config()


def test_backup_alone_is_used(tmp_path):
    p = tmp_path / "config.json"
    save(_calibrated(), p)
    save(_calibrated(), p)
    p.unlink()  # e.g. renamed to .bad by an earlier start
    assert load(p).slots[0].calibration is not None


def test_saves_are_forced_to_disk_before_replacing(tmp_path, monkeypatch):
    import gaime.config as c
    synced = []
    real = c.os.fsync
    monkeypatch.setattr(c.os, "fsync", lambda fd: synced.append(fd) or real(fd))
    save(Config(), tmp_path / "config.json")
    assert synced and not (tmp_path / "config.json.tmp").exists()


def test_pad_gesture_time_roundtrip_and_validation(tmp_path):
    path = tmp_path / "c.json"
    save(Config(), path)
    assert load(path).slots[0].pad_gesture_ms == 300
    cfg = Config()
    cfg.slots[0].pad_gesture_ms = 450
    save(cfg, path)
    assert load(path).slots[0].pad_gesture_ms == 450
    path.write_text(json.dumps({"slots": [{"pad_gesture_ms": 5}, {"pad_gesture_ms": "x"}]}), encoding="utf-8")
    assert [s.pad_gesture_ms for s in load(path).slots] == [100, 300]


def test_pad_gesture_target_roundtrip_and_validation(tmp_path):
    path = tmp_path / "c.json"
    save(Config(), path)
    assert load(path).slots[0].pad_gesture_target == "stick"
    cfg = Config()
    cfg.slots[0].pad_gesture_target = "dpad"
    save(cfg, path)
    assert load(path).slots[0].pad_gesture_target == "dpad"
    path.write_text(json.dumps({"slots": [{"pad_gesture_target": "mouse"}]}), encoding="utf-8")
    assert load(path).slots[0].pad_gesture_target == "stick"


def test_calibration_stays_with_its_screen_when_windows_swaps_the_display_names():
    u1, u2 = r"\?\display#gsm#uid1", r"\?\display#gsm#uid2"
    h1, h2 = [[1, 0, 0], [0, 1, 0], [0, 0, 1]], [[2, 0, 0], [0, 2, 0], [0, 0, 1]]
    p = Profile()
    store_calibration(p, Monitor(r"\.\DISPLAY1", 0, 0, 1920, 1080, True, u1), h1)
    store_calibration(p, Monitor(r"\.\DISPLAY2", 1920, 0, 1920, 1080, False, u2), h2)
    after_restart = Monitor(r"\.\DISPLAY1", 1920, 0, 1920, 1080, False, u2)  # same screen, new name
    assert active_calibration(p.calibrations, after_restart) == (h2, False)


def test_config_without_monitor_uids_still_loads(tmp_path):
    path = tmp_path / "config.json"
    save(Config(game_monitor=Monitor(r"\.\DISPLAY1", 0, 0, 1920, 1080, True)), path)
    d = json.loads(path.read_text(encoding="utf-8"))
    del d["game_monitor"]["uid"]
    path.write_text(json.dumps(d), encoding="utf-8")
    assert load(path).game_monitor == Monitor(r"\.\DISPLAY1", 0, 0, 1920, 1080, True)


def test_joystick_button_6_is_reserved_for_the_offscreen_shot():
    from gaime.config import _valid_action
    assert _valid_action({"kind": "joy", "value": "5"}, "vjoy:1") == Action("joy", "5")
    assert _valid_action({"kind": "joy", "value": "6"}, "vjoy:1") is None


def test_vjoy_gesture_target_roundtrip_and_validation(tmp_path):
    path = tmp_path / "c.json"
    save(Config(), path)
    assert load(path).slots[1].vjoy_gesture_target == "arrows"
    cfg = Config()
    cfg.slots[1].vjoy_gesture_target = "buttons"
    save(cfg, path)
    assert load(path).slots[1].vjoy_gesture_target == "buttons"
    path.write_text(json.dumps({"slots": [{"vjoy_gesture_target": "dpad"}]}), encoding="utf-8")
    assert load(path).slots[0].vjoy_gesture_target == "arrows"


def test_no_offscreen_shot_on_vjoy_or_pad(tmp_path):
    from gaime.config import mapping_for_output
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"slots": [{"output": "cursor", "mapping": {"B": {"kind": "offscreen"}}},
                                          {"output": "vjoy:1", "mapping": {"B": {"kind": "offscreen"}}}]}),
                    encoding="utf-8")
    a, b = load(path).slots
    assert a.mapping["B"] == Action("offscreen") and b.mapping["B"] == Action("none")
    custom = {"TRIGGER": Action("mouse", "left"), "B": Action("offscreen")}
    assert mapping_for_output(custom, "cursor", "x360:1")["B"] == Action("none")
    assert mapping_for_output(custom, "cursor", "cursor")["B"] == Action("offscreen")


def test_run_as_admin_roundtrip(tmp_path):
    path = tmp_path / "c.json"
    save(Config(), path)
    assert load(path).run_as_admin is False
    save(Config(run_as_admin=True), path)
    assert load(path).run_as_admin is True
