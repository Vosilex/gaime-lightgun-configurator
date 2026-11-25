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
