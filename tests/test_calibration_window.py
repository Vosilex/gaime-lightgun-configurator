import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gaime.geometry import Monitor  # noqa: E402
from gaime.ui import calibration_window as cw  # noqa: E402

MON = Monitor("x", 0, 0, 1920, 1080, True)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


class FakeEngine:
    def __init__(self):
        self.raw = self.buttons = None

    def set_raw_listener(self, cb, port=None):
        self.raw, self.raw_port = cb, port

    def set_button_listener(self, cb, port=None):
        self.buttons, self.button_port = cb, port


@pytest.fixture
def win(app, tmp_path, monkeypatch):
    monkeypatch.setattr(cw, "default_path", lambda: tmp_path / "config.json")
    eng, results = FakeEngine(), []
    w = cw.CalibrationWindow(eng, "p", MON, results.append)
    yield w, eng, results
    if not w._finished:
        w._finish(None)


def shoot(eng, t0, x, y):
    for i in range(20):
        eng.raw(t0 + i * 0.005, int(x), int(y), False)
    eng.raw(t0 + 0.1, int(x), int(y), True)
    eng.raw(t0 + 0.2, int(x), int(y), False)


def calibrate(w, eng):
    t0 = 0.0
    for px, py in w.targets:
        shoot(eng, t0, px / 0.192, py / 0.108)
        t0 += 1.0
    w._drain()


def test_shaky_shot_shows_message_instead_of_crashing(win):
    w, eng, _ = win
    for i in range(20):
        eng.raw(i * 0.005, 1000 + (i % 2) * 900, 1000, False)
    eng.raw(0.1, 1000, 1000, True)
    w._drain()
    assert w.msg  # "hold the gun still" flash


def test_gun_b_undoes_previous_target(win):
    w, eng, _ = win
    shoot(eng, 0.0, 1000, 1000)
    w._drain()
    assert w.session.index == 1
    eng.buttons("p", "B", True)
    eng.buttons("p", "B", False)
    w._drain()
    assert w.session.index == 0


def test_gun_a_saves_in_test_phase(win):
    w, eng, results = win
    calibrate(w, eng)
    assert w.h is not None
    eng.buttons("p", "A", True)
    w._drain()
    assert results and results[0] is not None


def test_gun_b_restarts_in_test_phase(win):
    w, eng, _ = win
    calibrate(w, eng)
    eng.buttons("p", "B", True)
    w._drain()
    assert w.h is None and w.session.index == 0


def test_pause_must_be_held_to_cancel(win, monkeypatch):
    w, eng, results = win
    now = [100.0]
    monkeypatch.setattr(cw.time, "monotonic", lambda: now[0])
    eng.buttons("p", "PAUSE", True)
    w._drain()
    now[0] += 0.5
    eng.buttons("p", "PAUSE", False)  # short press: nothing happens
    w._drain()
    assert not results
    eng.buttons("p", "PAUSE", True)
    w._drain()
    now[0] += 1.1
    w._drain()
    assert results == [None]


def test_calibration_listens_only_to_its_own_gun(win):
    _, eng, _ = win
    assert eng.raw_port == "p" and eng.button_port == "p"


def test_keys_html_marks_only_key_names():
    out = cw.keys_html("Gun: [B] — redo · hold [Pause]      (keyboard: [Esc] <x>)")
    assert "<b style='color:white'>B</b>" in out and "<b style='color:white'>Pause</b>" in out
    assert "<b style='color:white'>Esc</b>" in out and "&lt;x&gt;" in out
    assert "color:#aaaaaa" in out and "&nbsp;" * 6 in out and "[" not in out


def test_calibration_key_hints_mark_keys():
    from gaime.i18n import t
    for key in ("cal.keys", "cal.test_keys"):
        assert "[B]" in t(key) and "[Esc]" in t(key)


H = [[0.192, 0, 0], [0, 0.108, 0], [0, 0, 1.0]]  # raw 0..10000 -> 1920x1080


@pytest.fixture
def check(app, tmp_path, monkeypatch):
    monkeypatch.setattr(cw, "default_path", lambda: tmp_path / "config.json")
    eng, results = FakeEngine(), []
    w = cw.CalibrationWindow(eng, "p", MON, results.append, test_only=H)
    yield w, eng, results, tmp_path
    if not w._finished:
        w._finish(None)


def test_test_only_starts_on_the_test_targets_with_the_saved_calibration(check):
    w, eng, _, _ = check
    assert w.h == H
    x, y = w.checks[0]
    eng.raw(0.0, x / 0.192, y / 0.108, False)
    eng.raw(0.1, x / 0.192, y / 0.108, True)
    w._drain()
    assert w.check_err[0] is not None and w.check_err[0] < 0.5


def test_test_only_a_and_enter_do_not_close_esc_closes_without_a_calibration(check):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    w, eng, results, tmp_path = check
    eng.buttons("p", "A", True)
    w._drain()
    w.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier))
    assert results == [] and not w._finished
    w.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
    assert results == [None] and w._finished
    assert not (tmp_path / "last_calibration.json").exists()


def test_test_only_b_clears_the_shots(check):
    w, eng, results, _ = check
    x, y = w.checks[1]
    eng.raw(0.0, x / 0.192, y / 0.108, True)
    w._drain()
    assert w.shots
    eng.buttons("p", "B", True)
    w._drain()
    assert not w.shots and w.h == H and w.check_err == [None] * 4 and results == []


def test_test_only_smoothing_starts_from_the_tab_and_a_or_enter_toggles_it(app, tmp_path, monkeypatch):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    monkeypatch.setattr(cw, "default_path", lambda: tmp_path / "config.json")
    eng = FakeEngine()
    w = cw.CalibrationWindow(eng, "p", MON, lambda h: None, test_only=H, smoothing=True, smoothing_strength=8)
    try:
        assert w.smoothing and w.smoother.strength == 8
        eng.buttons("p", "A", True)
        eng.buttons("p", "A", False)
        w._drain()
        assert not w.smoothing and not w._finished
        w.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier))
        assert w.smoothing and not w._finished
    finally:
        w._finish(None)


def test_no_smoothing_during_a_real_calibration(app, tmp_path, monkeypatch):
    monkeypatch.setattr(cw, "default_path", lambda: tmp_path / "config.json")
    w = cw.CalibrationWindow(FakeEngine(), "p", MON, lambda h: None, smoothing=True)
    try:
        assert not w.smoothing
    finally:
        w._finish(None)


def test_test_only_smoothing_lags_the_crosshair_but_shots_and_error_stay_raw(check):
    w, eng, _, _ = check
    w.smoothing = True
    x, y = w.checks[0]
    for i in range(10):  # steady on the target
        eng.raw(i * 0.01, x / 0.192, y / 0.108, False)
    w._drain()
    x2, y2 = w.checks[3]
    eng.raw(0.11, x2 / 0.192, y2 / 0.108, True)  # a jump and a shot at the same moment
    w._drain()
    cx, cy = w.cursor
    assert abs(cx - x2) > 5 or abs(cy - y2) > 5  # the smoothed crosshair has not caught up yet
    sx, sy = w.shots[-1]
    assert abs(sx - x2) < 1 and abs(sy - y2) < 1  # the shot lands where the gun pointed
    assert w.check_err[3] is not None and w.check_err[3] < 0.5


def test_test_only_sleep_reports_do_not_move_the_crosshair(check):
    w, eng, _, _ = check
    x, y = w.checks[0]
    eng.raw(0.0, x / 0.192, y / 0.108, False)
    eng.raw(0.01, 10000, 10000, False)
    w._drain()
    cx, cy = w.cursor
    assert abs(cx - x) < 1 and abs(cy - y) < 1
