from gaime.calibration import CalibrationSession, apply_homography, error_pct



def targets_px(w=1920, h=1080):
    return [(fx * w, fy * h) for fy in (0.1, 0.5, 0.9) for fx in (0.1, 0.5, 0.9)]


def shoot(session, t0, x, y, steady=True):
    """Feed 20 samples (100 ms) before a trigger press at t0+0.1, then the press."""
    ev = None
    for i in range(20):
        jitter = 0 if steady else (i % 2) * 400
        ev = session.feed(t0 + i * 0.005, x + jitter, y, False) or ev
    return session.feed(t0 + 0.1, x, y, True)


def raw_for(px, py):
    return px / 0.192, py / 0.108  # inverse of a perfect raw->screen scale


def test_session_accepts_nine_points_and_fits():
    s = CalibrationSession(targets_px())
    events = []
    for i, (px, py) in enumerate(targets_px()):
        events.append(shoot(s, i * 1.0, *raw_for(px, py)))
        s.feed(i * 1.0 + 0.2, 0, 0, False)  # release
    assert [e[0] for e in events] == ["accepted"] * 8 + ["done"]
    h = events[-1][1]
    x, y = apply_homography(h, *raw_for(960, 540))
    assert abs(x - 960) < 0.5 and abs(y - 540) < 0.5


def test_session_rejects_shaky_shot_and_stays_on_target():
    s = CalibrationSession(targets_px())
    ev = shoot(s, 0.0, 1000, 1000, steady=False)
    assert ev == ("rejected", 0) and s.index == 0


def test_session_undo_goes_back_one_target():
    s = CalibrationSession(targets_px())
    shoot(s, 0.0, *raw_for(192, 108))
    s.feed(0.2, 0, 0, False)
    assert s.index == 1
    s.undo()
    assert s.index == 0


def test_session_reports_error_for_degenerate_shots():
    s = CalibrationSession(targets_px())
    ev = None
    for i in range(9):
        ev = shoot(s, i * 1.0, 5000, 5000)
        s.feed(i * 1.0 + 0.2, 0, 0, False)
    assert ev[0] == "error"
    assert s.index == 0  # restarted


def test_error_pct():
    h = [[0.192, 0, 0], [0, 0.108, 0], [0, 0, 1]]
    assert error_pct(h, raw_for(960, 540), (960, 540), 1920) < 0.01
    assert abs(error_pct(h, raw_for(979.2, 540), (960, 540), 1920) - 1.0) < 0.01


def test_session_asks_to_repeat_a_wrong_but_steady_point():
    s = CalibrationSession(targets_px())
    pts = [raw_for(px, py) for px, py in targets_px()]
    pts[4] = raw_for(192, 108)  # centre shot aimed at the top-left target
    ev = None
    for i, (x, y) in enumerate(pts):
        ev = shoot(s, i * 1.0, x, y)
        s.feed(i * 1.0 + 0.2, 0, 0, False)
    assert ev == ("repeat", 4) and s.index == 4
    ev = shoot(s, 20.0, *raw_for(960, 540))
    assert ev[0] == "done"


def test_session_tolerates_small_aiming_noise():
    # field data at 2 m: per-point residuals around 2-3% of width must not trigger "repeat"
    s = CalibrationSession(targets_px())
    pts = [raw_for(px, py) for px, py in targets_px()]
    pts[0] = raw_for(192 + 150, 108)  # leaves a ~2.9% residual after the fit
    ev = None
    for i, (x, y) in enumerate(pts):
        ev = shoot(s, i * 1.0, x, y)
        s.feed(i * 1.0 + 0.2, 0, 0, False)
    assert ev[0] == "done"


def test_session_asks_for_at_most_one_repeat():
    s = CalibrationSession(targets_px())
    pts = [raw_for(px, py) for px, py in targets_px()]
    bad = raw_for(192, 108)  # centre always shot at the top-left target
    pts[4] = bad
    ev = None
    for i, (x, y) in enumerate(pts):
        ev = shoot(s, i * 1.0, x, y)
        s.feed(i * 1.0 + 0.2, 0, 0, False)
    assert ev == ("repeat", 4)
    ev = shoot(s, 20.0, *bad)  # the owner misses again
    assert ev[0] == "done"


def test_session_exposes_points_for_diagnostics():
    s = CalibrationSession(targets_px())
    for i, (px, py) in enumerate(targets_px()):
        shoot(s, i * 1.0, *raw_for(px, py))
        s.feed(i * 1.0 + 0.2, 0, 0, False)
    d = s.diagnostics()
    assert len(d["points"]) == 9 and len(d["targets"]) == 9 and d["repeats"] == []


# --- gun-button controls in the calibration window (fixes #1) --------------------------
from gaime.calibration import button_action  # noqa: E402


def test_button_actions_per_phase():
    assert button_action("targets", "B") == "undo"
    assert button_action("targets", "A") is None
    assert button_action("targets", "PAUSE") == "cancel_hold"
    assert button_action("test", "A") == "save"
    assert button_action("test", "B") == "restart"
    assert button_action("test", "PAUSE") == "cancel_hold"
    assert button_action("test", "COIN") is None
    assert button_action("targets", "TRIGGER") is None  # trigger is the shot itself
