import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gaime.calibration import apply_homography  # noqa: E402
from gaime.config import Config, Profile  # noqa: E402
from gaime.engine import Engine  # noqa: E402
from gaime.geometry import Monitor  # noqa: E402
from gaime.ui import settings_window as sw  # noqa: E402
from tests.fakes import GUN, PORT, PRIM, FakeHidHide, FakeOutput, FakeReader  # noqa: E402

SEC = Monitor(r"\.\DISPLAY9", 1920, 0, 1920, 1080, False)
SCALE_H = [[0.192, 0.0, 0.0], [0.0, 0.108, 0.0], [0.0, 0.0, 1.0]]


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


class NoAutostart:
    def is_enabled(self):
        return False


@pytest.fixture
def setup(app, monkeypatch):
    monkeypatch.setattr(sw, "list_monitors", lambda: [PRIM, SEC])
    cfg = Config(slots=[Profile(PORT, calibration=SCALE_H, monitor=PRIM), Profile.for_slot(1)])
    out = FakeOutput()
    eng = Engine(cfg, FakeHidHide(), [out, FakeOutput()], find=lambda: [GUN], reader_factory=FakeReader,
                 monitors=lambda: [PRIM, SEC], vdesk=lambda: (0, 0, 3840, 1080), spawn=lambda fn: fn(),
                 key_driver=lambda p: None)
    eng.start()
    saves = []
    w = sw.SettingsWindow(eng, lambda: saves.append(1), NoAutostart(), "x")
    yield w, eng, out, saves
    w.shutdown()


def test_choosing_game_monitor_moves_gun_there_immediately(setup):
    w, eng, out, saves = setup
    w.monitor_combo.setCurrentIndex(w.monitor_combo.findData(SEC.device))
    w.monitor_chosen()
    p = eng.config.slots[0]
    assert p.monitor == SEC and saves
    x, y = apply_homography(p.calibration, 5000, 5000)
    assert abs(x - (1920 + 960)) < 1e-6 and abs(y - 540) < 1e-6
    FakeReader.instances[-1].on_sample(__import__("gaime.report", fromlist=["TouchSample"]).TouchSample(False, True, 5000, 5000))
    assert out.calls[-1] == ("move", 2880, 540)


# --- notifications switch (fixes #3) ---------------------------------------------------------
def test_tray_notifications_follow_config(setup, monkeypatch):
    from gaime.ui.tray import Tray
    w, eng, _, _ = setup
    tray = Tray(eng, w, QApplication.instance())
    shown = []
    monkeypatch.setattr(tray, "showMessage", lambda *a: shown.append(a[1]))
    eng.config.notifications = False
    eng.toggle_user_pause()
    tray.refresh()
    assert shown == []
    eng.config.notifications = True
    eng.toggle_user_pause()
    tray.refresh()
    assert len(shown) == 1
    tray.notify("important", important=True)
    eng.config.notifications = False
    tray.notify("important", important=True)
    assert shown[-2:] == ["important", "important"]
    tray.hide()


def test_settings_checkbox_disables_notifications(setup):
    w, eng, _, saves = setup
    w.notify_box.setChecked(True)
    assert eng.config.notifications is False and saves
    w.notify_box.setChecked(False)
    assert eng.config.notifications is True


# --- remappable pause shortcut + about ---------------------------------------------------------
def test_apply_hotkey_success_saves_and_updates_label(app, monkeypatch):
    from gaime.hotkey import MOD_ALT
    monkeypatch.setattr(sw, "list_monitors", lambda: [PRIM])
    eng = Engine(Config(slots=[Profile(PORT), Profile.for_slot(1)]), FakeHidHide(), [FakeOutput(), FakeOutput()], find=lambda: [GUN],
                 reader_factory=FakeReader, monitors=lambda: [PRIM], vdesk=lambda: (0, 0, 1920, 1080))
    eng.start()
    calls, saves = [], []
    w = sw.SettingsWindow(eng, lambda: saves.append(1), NoAutostart(), "x",
                          on_hotkey=lambda m, k: calls.append((m, k)) or True)
    assert w.apply_hotkey(MOD_ALT, 0x50) is True
    assert eng.config.pause_hotkey == [MOD_ALT, 0x50] and calls == [(MOD_ALT, 0x50)] and saves
    assert w.hotkey_label.text() == "Alt+P"
    w.shutdown()


def test_apply_hotkey_taken_keeps_previous(app, monkeypatch):
    from gaime.hotkey import DEFAULT_HOTKEY, MOD_ALT
    monkeypatch.setattr(sw, "list_monitors", lambda: [PRIM])
    eng = Engine(Config(slots=[Profile(PORT), Profile.for_slot(1)]), FakeHidHide(), [FakeOutput(), FakeOutput()], find=lambda: [GUN],
                 reader_factory=FakeReader, monitors=lambda: [PRIM], vdesk=lambda: (0, 0, 1920, 1080))
    eng.start()
    w = sw.SettingsWindow(eng, lambda: None, NoAutostart(), "x", on_hotkey=lambda m, k: False)
    assert w.apply_hotkey(MOD_ALT, 0x50) is False
    assert eng.config.pause_hotkey == list(DEFAULT_HOTKEY) and w.hotkey_label.text() == "Ctrl+Shift+Q"
    w.shutdown()


def test_about_dialog_shows_version_and_link(app):
    from gaime import GITHUB_URL, __version__
    from gaime.ui.about import AboutDialog
    from PySide6.QtWidgets import QLabel
    dlg = AboutDialog()
    texts = " ".join(lb.text() for lb in dlg.findChildren(QLabel))
    assert __version__ in texts and GITHUB_URL in texts
