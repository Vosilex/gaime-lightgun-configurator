from gaime.config import Action, Config, Profile, load, save
from gaime.geometry import Monitor


def test_profile_default_mapping():
    p = Profile("port")
    assert p.mapping["TRIGGER"] == Action("mouse", "left")
    assert all(p.mapping[k] == Action("none") for k in ("A", "B", "COIN", "PAUSE"))
    assert (p.offscreen_hold_ms, p.offscreen_settle_ms) == (50, 30)


def test_config_roundtrip(tmp_path):
    p = Profile("USB\\VID_2E2C&PID_0631\\5&376ABA2D&0&3", name="Gun",
                calibration=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
                monitor=Monitor("\\\\.\\DISPLAY1", 0, 0, 1920, 1080, True))
    p.mapping["A"] = Action("key", "0x1B")
    p.mapping["B"] = Action("offscreen")
    cfg = Config(profiles={p.port_id: p}, autostart=True)
    path = tmp_path / "config.json"
    save(cfg, path)
    assert load(path) == cfg


def test_load_missing_returns_defaults(tmp_path):
    assert load(tmp_path / "nope.json") == Config(profiles={})


def test_load_corrupt_config_backs_up_and_defaults(tmp_path):
    p = tmp_path / "config.json"
    p.write_text("{not json")
    cfg = load(p)
    assert cfg.profiles == {} and (tmp_path / "config.json.bad").exists()


def test_load_non_object_json_backs_up_and_defaults(tmp_path):
    p = tmp_path / "config.json"
    p.write_text("[]")
    assert load(p).profiles == {} and (tmp_path / "config.json.bad").exists()


def test_load_drops_invalid_values(tmp_path):
    import json
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"profiles": [{"port_id": "x", "calibration": [[1, 2]],
                                           "mapping": {"A": {"kind": "mouse", "value": "foo"},
                                                       "B": {"kind": "key", "value": "zz"},
                                                       "COIN": {"kind": "key", "value": "0x1B"}}}]}))
    prof = load(p).profiles["x"]
    assert prof.calibration is None
    assert prof.mapping["A"] == Action("none") and prof.mapping["B"] == Action("none")
    assert prof.mapping["COIN"] == Action("key", "0x1B")


def test_correction_roundtrip_and_validation(tmp_path):
    import json
    corr = [[float(i), -float(i)] for i in range(9)]
    p = Profile("x", calibration=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]], correction=corr)
    path = tmp_path / "config.json"
    save(Config(profiles={"x": p}), path)
    assert load(path).profiles["x"].correction == corr
    path.write_text(json.dumps({"profiles": [{"port_id": "x", "correction": [[1, 2]] * 4}]}))
    assert load(path).profiles["x"].correction is None
