import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from gaime.calibration import apply_homography  # noqa: E402
from gaime.config import Config, Profile, store_calibration  # noqa: E402
from gaime.engine import Engine  # noqa: E402
from gaime.geometry import Monitor  # noqa: E402
from gaime.ui import settings_window as sw  # noqa: E402
from tests.fakes import GUN, PORT, PRIM, FakeHidHide, FakeOutput, FakeReader  # noqa: E402

SEC = Monitor(r"\.\DISPLAY9", 1920, 0, 1920, 1080, False)
SCALE_H = [[0.192, 0.0, 0.0], [0.0, 0.108, 0.0], [0.0, 0.0, 1.0]]


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


class StatusOutput(FakeOutput):
    """Stands in for VJoyOutput: reports a vJoy status."""
    vjoy_status = "not_installed"

    def status(self):
        return self.vjoy_status

    def poll(self):
        pass


def fake_output_factory(spec):
    if spec == "cursor":
        return FakeOutput()
    out = StatusOutput()
    out.vjoy_status = "missing" if spec == "vjoy:2" else "ok"
    return out


class NoAutostart:
    def __init__(self, ok=True):
        self.ok, self.calls = ok, []

    def is_on(self):
        return False

    def apply(self, on, admin, cmd, elevated):
        self.calls.append((on, admin, elevated))
        return self.ok


@pytest.fixture
def setup(app, monkeypatch):
    monkeypatch.setattr("gaime.ui.settings_window.list_monitors", lambda: [PRIM, SEC])
    p0 = Profile(PORT)
    store_calibration(p0, PRIM, SCALE_H)
    cfg = Config(slots=[p0, Profile.for_slot(1)], game_monitor=PRIM)
    out = FakeOutput()
    eng = Engine(cfg, FakeHidHide(), [out, StatusOutput()], output_factory=fake_output_factory,
                 find=lambda: [GUN], reader_factory=FakeReader,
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
    w.game_monitor_chosen()
    p = eng.config.slots[0]
    assert eng.config.game_monitor == SEC and p.monitor == SEC and saves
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
    monkeypatch.setattr("gaime.ui.settings_window.list_monitors", lambda: [PRIM])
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
    monkeypatch.setattr("gaime.ui.settings_window.list_monitors", lambda: [PRIM])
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
    assert "https://ko-fi.com/vosilex" in texts and "wesprzeć" in texts


# --- two guns: tabs, gun selector, vJoy status -----------------------------------------------
def test_two_gun_tabs_and_camera_tab(setup):
    w = setup[0]
    assert w.tabs.count() == 3 and len(w.gun_tabs) == 2
    assert [w.tabs.tabText(i) for i in range(3)] == ["Pistolet 1", "Pistolet 2", "Kamera"]


def test_selecting_gun_in_tab2_moves_it_from_tab1(setup):
    w, eng, _, saves = setup
    tab2 = w.gun_tabs[1]
    tab2.refresh()
    tab2.port_combo.setCurrentIndex(tab2.port_combo.findData(PORT))
    tab2.port_chosen()
    assert eng.config.slots[0].port_id is None and eng.config.slots[1].port_id == PORT and saves
    tab2.port_combo.setCurrentIndex(tab2.port_combo.findData(None))
    tab2.port_chosen()
    assert eng.config.slots[1].port_id is None


def test_tab2_lists_joystick_buttons_tab1_does_not(setup):
    w, eng, _, _ = setup
    eng.assign(1, PORT)
    w.gun_tabs[1].refresh()
    items = lambda tab: [tab.combos["A"].itemText(i) for i in range(tab.combos["A"].count())]
    assert "Joystick: przycisk 2" in items(w.gun_tabs[1])
    assert not any(x.startswith("Joystick") for x in items(w.gun_tabs[0]))


def test_vjoy_status_text_shown_in_tab2(setup):
    w = setup[0]
    w.gun_tabs[1].refresh()
    assert "vJoy" in w.gun_tabs[1].output_status.text() and "zainstaluj vJoy" in w.gun_tabs[1].output_status.text() and "github" not in w.gun_tabs[1].output_status.text()
    assert "vJoy" not in w.gun_tabs[0].output_status.text()


def test_tray_shows_both_slots_and_calibrate_submenu(setup):
    from gaime.ui.tray import Tray
    w, eng, _, _ = setup
    tray = Tray(eng, w, QApplication.instance())
    tray.refresh()
    assert tray.toolTip() == "GAIME — P1: aktywny · P2: brak pistoletu"
    actions = tray.calibrate_menu.actions()
    assert [a.text() for a in actions] == ["Pistolet 1", "Pistolet 2"]
    assert actions[0].isEnabled() and not actions[1].isEnabled()
    tray.hide()


def test_mapping_list_shows_every_option_and_key_capture_before_joystick(setup):
    w, eng, _, _ = setup
    eng.assign(1, PORT)
    tab = w.gun_tabs[1]
    tab.refresh()
    cb = tab.combos["A"]
    texts = [cb.itemText(i) for i in range(cb.count())]
    assert cb.maxVisibleItems() >= cb.count()
    assert texts.index("Klawisz…") < texts.index("Joystick: przycisk 1")


def test_no_offscreen_shot_choice_on_vjoy_or_pad(setup):
    w, eng, _, _ = setup
    eng.assign(1, PORT)
    tab1, tab2 = w.gun_tabs
    for tab in (tab1, tab2):
        tab._load_profile()
    texts = lambda tab: [tab.combos["B"].itemText(i) for i in range(tab.combos["B"].count())]  # noqa: E731
    assert "Strzał poza ekran" in texts(tab1)  # cursor
    assert "Strzał poza ekran" not in texts(tab2)  # vJoy


# --- mapping changes need Save (owner: too easy to change by accident) ---------------------
def choose(tab, name, text):
    cb = tab.combos[name]
    cb.setCurrentIndex([cb.itemText(i) for i in range(cb.count())].index(text))
    tab.mapping_chosen(name)


def test_mapping_change_is_a_draft_until_saved(setup):
    from gaime.config import Action
    w, eng, out, saves = setup
    tab = w.gun_tabs[0]
    assert not tab.save_button.isEnabled() and not tab.cancel_button.isEnabled()
    saves.clear()
    choose(tab, "A", "Mysz: prawy")
    assert eng.config.slots[0].mapping["A"] == Action("none") and saves == []
    assert tab.save_button.isEnabled() and tab.cancel_button.isEnabled()
    eng.on_key(PORT, "A", True)
    assert ("mouse", "right", True) not in out.calls  # the gun still uses the saved mapping
    tab.save_mapping()
    assert eng.config.slots[0].mapping["A"] == Action("mouse", "right") and saves
    assert not tab.save_button.isEnabled()


def test_cancel_restores_the_saved_mapping_and_timings(setup):
    from gaime.config import Action
    w, eng, _, _ = setup
    tab = w.gun_tabs[0]
    choose(tab, "TRIGGER", "Brak")
    tab.hold.setValue(200)
    assert tab.save_button.isEnabled()
    tab.cancel_mapping()
    assert tab.combos["TRIGGER"].currentText() == "Mysz: lewy" and tab.hold.value() == 50
    assert eng.config.slots[0].mapping["TRIGGER"] == Action("mouse", "left")
    assert eng.config.slots[0].offscreen_hold_ms == 50 and not tab.save_button.isEnabled()


def test_camera_tab_lists_gun_cameras_with_port_and_player(setup):
    w, eng, _, _ = setup
    cam = w.camera_tab
    cam.populate([(PORT, object()), (r"USB\VID_2E2C&PID_0631\5&376ABA2D&0&4", object())])
    texts = [cam.camera_combo.itemText(i) for i in range(cam.camera_combo.count())]
    assert texts == ["Port USB 3 — Pistolet 1", "Port USB 4"]


# --- fixes-ui ----------------------------------------------------------------------------------
def test_hidden_window_does_not_refresh_gun_tabs(setup, monkeypatch):
    w = setup[0]
    calls = []
    for tab in w.gun_tabs:
        monkeypatch.setattr(tab, "refresh", lambda tab=tab: calls.append(tab.slot))
    w.hide()
    w.refresh()
    assert calls == []


def test_active_tab_is_remembered_in_config(setup):
    w, eng, _, saves = setup
    w.tabs.setCurrentIndex(1)
    assert eng.config.last_tab == 1 and saves
    w2 = sw.SettingsWindow(eng, lambda: None, NoAutostart(), "x")
    assert w2.tabs.currentIndex() == 1
    w2.shutdown()


def test_other_calibrate_buttons_disabled_while_calibrating(setup):
    w, eng, _, _ = setup
    tab1, tab2 = w.gun_tabs
    eng.assign(1, r"USB\VID_2E2C&PID_0631\5&376ABA2D&0&4")  # a second (absent) gun in tab 2
    eng.set_raw_listener(lambda *a: None, port=PORT)  # tab 1 is calibrating
    tab1.refresh()
    tab2.refresh()
    assert not tab1.cal_button.isEnabled() and not tab2.cal_button.isEnabled()
    assert eng.calibrating is True
    eng.set_raw_listener(None)
    tab2.refresh()
    assert tab2.cal_button.isEnabled() and eng.calibrating is False


# --- output select ---------------------------------------------------------------------------
def test_output_select_lists_cursor_and_vjoy_devices(setup, monkeypatch):
    monkeypatch.setattr("gaime.ui.gun_tab.existing_devices", lambda: [1, 2])
    w = setup[0]
    tab1 = w.gun_tabs[0]
    tab1._load_profile()
    items = [tab1.output_combo.itemText(i) for i in range(tab1.output_combo.count())]
    assert items == ["Kursor myszy", "vJoy Device 1", "vJoy Device 2"] and tab1.output_combo.currentData() == "cursor"


def test_output_select_always_lists_one_vjoy_device_per_tab(setup, monkeypatch):
    monkeypatch.setattr("gaime.ui.gun_tab.existing_devices", lambda: [1])  # only device 1 enabled in vJoy
    w, eng, _, _ = setup
    tab1 = w.gun_tabs[0]
    tab1._load_profile()
    items = [tab1.output_combo.itemText(i) for i in range(tab1.output_combo.count())]
    assert items == ["Kursor myszy", "vJoy Device 1", "vJoy Device 2"]
    tab1.output_combo.setCurrentIndex(tab1.output_combo.findData("vjoy:2"))
    tab1.output_chosen()
    assert [s.output for s in eng.config.slots] == ["vjoy:2", "vjoy:1"]  # both guns on vJoy, cursor unused


def test_choosing_cursor_in_tab2_swaps_with_tab1(setup):
    w, eng, _, saves = setup
    tab2 = w.gun_tabs[1]
    tab2._load_profile()
    tab2.output_combo.setCurrentIndex(tab2.output_combo.findData("cursor"))
    tab2.output_chosen()
    assert [s.output for s in eng.config.slots] == ["vjoy:1", "cursor"] and saves


def test_joystick_choices_follow_output_not_tab(setup):
    w, eng, _, _ = setup
    eng.set_output(1, "cursor")
    tab1, tab2 = w.gun_tabs
    for tab in (tab1, tab2):
        tab._load_profile()
    items = lambda tab: [tab.combos["A"].itemText(i) for i in range(tab.combos["A"].count())]
    assert "Joystick: przycisk 2" in items(tab1) and not any(x.startswith("Joystick") for x in items(tab2))


def test_vjoy_device_list_and_missing_status(setup, monkeypatch):
    monkeypatch.setattr("gaime.ui.gun_tab.existing_devices", lambda: [1])
    w, eng, _, _ = setup
    eng.set_output(0, "vjoy:2")
    tab1 = w.gun_tabs[0]
    tab1._load_profile()
    tab1.refresh()
    assert tab1.output_combo.currentData() == "vjoy:2"  # current output listed even if not configured
    assert "Configure vJoy" in tab1.output_status.text()
    w.gun_tabs[1].refresh()
    assert "Configure vJoy" not in w.gun_tabs[1].output_status.text()  # tab 2 keeps its own vJoy device


# --- output-select review fixes -------------------------------------------------------------
def test_swap_from_the_other_tab_discards_this_tabs_draft(setup):
    from gaime.config import Action
    w, eng, _, _ = setup
    tab1, tab2 = w.gun_tabs
    choose(tab1, "A", "Mysz: prawy")  # unsaved draft in tab 1 (cursor)
    assert tab1.save_button.isEnabled()
    tab2._load_profile()
    tab2.output_combo.setCurrentIndex(tab2.output_combo.findData("cursor"))
    tab2.output_chosen()  # tab 1 becomes vjoy:1
    tab1.refresh()
    assert not tab1.save_button.isEnabled()
    assert tab1.combos["TRIGGER"].currentText() == "Joystick: przycisk 1"
    assert eng.config.slots[0].mapping["TRIGGER"] == Action("joy", "1")


def test_missing_vjoy_status_names_the_right_device(setup):
    w, eng, _, _ = setup
    eng.set_output(0, "vjoy:2")
    tab1 = w.gun_tabs[0]
    tab1._load_profile()
    tab1.refresh()
    assert "urządzenie 2" in tab1.output_status.text() and "urządzenie 1" not in tab1.output_status.text()


def test_vjoy_list_refreshes_when_a_gun_tab_is_shown(setup, monkeypatch):
    w = setup[0]
    devices = [[1]]
    monkeypatch.setattr("gaime.ui.gun_tab.existing_devices", lambda: devices[0])
    w.tabs.setCurrentIndex(2)  # camera tab
    devices[0] = [1, 2]  # device 2 enabled in Configure vJoy meanwhile
    w.tabs.setCurrentIndex(0)
    tab1 = w.gun_tabs[0]
    assert tab1.output_combo.findData("vjoy:2") >= 0
    devices[0] = [1, 2, 3]
    w.hide()
    w.show()
    assert w.gun_tabs[0].output_combo.findData("vjoy:3") >= 0


# --- shared game monitor -----------------------------------------------------------------------
def test_game_monitor_select_is_shared_not_per_tab(setup):
    w = setup[0]
    assert w.monitor_combo.count() == 2 and w.monitor_combo.currentData() == PRIM.device
    assert not any(hasattr(tab, "monitor_combo") for tab in w.gun_tabs)


def test_game_monitor_change_releases_and_recomputes(setup):
    from gaime.report import TouchSample
    w, eng, out, _ = setup
    FakeReader.instances[-1].on_sample(TouchSample(True, True, 5000, 5000))  # trigger held on the cursor
    w.monitor_combo.setCurrentIndex(w.monitor_combo.findData(SEC.device))
    w.game_monitor_chosen()
    assert ("mouse", "left", False) in out.calls
    assert eng.config.slots[0].calibration_transferred is True
    w.monitor_combo.setCurrentIndex(w.monitor_combo.findData(PRIM.device))
    w.game_monitor_chosen()
    assert eng.config.slots[0].calibration == SCALE_H and not eng.config.slots[0].calibration_transferred


def test_transferred_calibration_hint(setup):
    w, eng, _, _ = setup
    w.monitor_combo.setCurrentIndex(w.monitor_combo.findData(SEC.device))
    w.game_monitor_chosen()
    tab1 = w.gun_tabs[0]
    tab1.refresh()
    assert "przeniesiona" in tab1.cal_info.text()


def test_calibration_is_stored_for_the_game_monitor(setup):
    w, eng, _, _ = setup
    tab1 = w.gun_tabs[0]
    w.monitor_combo.setCurrentIndex(w.monitor_combo.findData(SEC.device))
    w.game_monitor_chosen()
    tab1._calibration_done([[0.2, 0.0, 1920.0], [0.0, 0.1, 0.0], [0.0, 0.0, 1.0]])
    entries = [e.monitor.device for e in eng.config.slots[0].calibrations]
    assert entries == [PRIM.device, SEC.device] and not eng.config.slots[0].calibration_transferred


# --- global-monitor review fixes --------------------------------------------------------------
NEW_H = [[0.2, 0.0, 1920.0], [0.0, 0.1, 0.0], [0.0, 0.0, 1.0]]


def test_calibrating_after_the_game_monitor_changed_clears_stale(setup):
    w, eng, _, _ = setup
    eng.config.game_monitor = Monitor(SEC.device, SEC.x, SEC.y, 2560, 1440, False)  # resolution changed since
    assert eng.calibration_stale(0)
    tab1 = w.gun_tabs[0]
    tab1._cal_monitor = eng.monitor_for(0)[0]
    tab1._calibration_done(NEW_H)
    assert eng.config.game_monitor == eng.monitor_for(0)[0] and not eng.calibration_stale(0)
    assert eng.config.slots[0].calibration == NEW_H and not eng.config.slots[0].calibration_transferred


def test_fresh_install_calibration_sets_the_game_monitor(setup):
    w, eng, _, _ = setup
    eng.config.game_monitor = None
    tab1 = w.gun_tabs[0]
    tab1._cal_monitor = eng.monitor_for(0)[0]
    tab1._calibration_done(SCALE_H)
    assert eng.config.game_monitor == PRIM


def test_monitor_select_disabled_while_calibrating(setup):
    w, eng, _, _ = setup
    eng.set_raw_listener(lambda *a: None, port=PORT)
    w.show()
    w.refresh()
    assert not w.monitor_combo.isEnabled()
    eng.set_raw_listener(None)
    w.refresh()
    assert w.monitor_combo.isEnabled()
    w.hide()


def test_calibration_info_and_button_share_one_row(setup):
    w = setup[0]
    tab1 = w.gun_tabs[0]
    w.show()
    QApplication.processEvents()
    info, button = tab1.cal_info.geometry(), tab1.cal_button.geometry()
    assert info.top() < button.bottom() and button.top() < info.bottom()  # vertically overlapping = same row
    assert info.right() <= button.left()
    w.hide()


def test_monitor_list_refreshes_when_the_dropdown_opens(setup, monkeypatch):
    w = setup[0]
    third = Monitor(r"\.\DISPLAY7", 3840, 0, 1280, 1024, False)
    monkeypatch.setattr("gaime.ui.settings_window.list_monitors", lambda: [PRIM, SEC, third])
    assert w.monitor_combo.findData(third.device) < 0
    w.monitor_combo.showPopup()
    assert w.monitor_combo.findData(third.device) >= 0
    assert w.monitor_combo.currentData() == PRIM.device  # current choice kept
    w.monitor_combo.hidePopup()


# --- monitors plugged / unplugged ---------------------------------------------------------------
SEC_H = [[0.192, 0.0, 1920.0], [0.0, 0.108, 0.0], [0.0, 0.0, 1.0]]


def test_game_monitor_gone_switches_to_the_remaining_one_with_its_calibration(setup, monkeypatch):
    w, eng, _, saves = setup
    store_calibration(eng.config.slots[0], SEC, SEC_H)
    eng.config.game_monitor = PRIM
    sec_now_primary = Monitor(SEC.device, 0, 0, 1920, 1080, True)  # Windows moves the last monitor to 0,0
    monkeypatch.setattr("gaime.ui.settings_window.list_monitors", lambda: [sec_now_primary])
    eng._monitors = lambda: [sec_now_primary]
    saves.clear()
    w.sync_game_monitor()
    p = eng.config.slots[0]
    assert eng.config.game_monitor == sec_now_primary and saves
    assert not eng.calibration_stale(0) and not p.calibration_transferred
    assert w.monitor_combo.count() == 1 and w.monitor_combo.currentData() == SEC.device


def test_same_monitor_with_new_resolution_stays_the_game_monitor(setup, monkeypatch):
    w, eng, _, _ = setup
    prim_hd = Monitor(PRIM.device, 0, 0, 1280, 720, True)
    monkeypatch.setattr("gaime.ui.settings_window.list_monitors", lambda: [prim_hd, SEC])
    eng._monitors = lambda: [prim_hd, SEC]
    w.sync_game_monitor()
    assert eng.config.game_monitor == prim_hd and eng.config.slots[0].calibration_transferred


def test_nothing_changes_when_the_game_monitor_is_still_there(setup):
    w, eng, _, saves = setup
    saves.clear()
    w.sync_game_monitor()
    assert eng.config.game_monitor == PRIM and saves == []


def test_shutdown_disconnects_from_screen_signals(setup):
    w = setup[0]
    assert w._screen_slots  # connected to every screen's geometry signal
    w.shutdown()
    assert w._screen_slots == [] and w._screens_removed_slot is None


# --- laptop test fixes ---------------------------------------------------------------------------
def test_mapping_is_on_the_right_of_the_gun_tab(setup):
    w = setup[0]
    tab1 = w.gun_tabs[0]
    tab1.mapping_toggle.setChecked(True)  # folded by default
    w.show()
    QApplication.processEvents()
    g, live = tab1.mapping_group, tab1.live_group
    mapping_left = g.mapTo(tab1, g.rect().topLeft())
    live_br = live.mapTo(tab1, live.rect().bottomRight())
    assert mapping_left.x() >= live_br.x() and mapping_left.y() <= live_br.y()
    w.hide()


def test_needs_replug_without_serial_fix_offers_the_fix(setup, monkeypatch):
    w, eng, _, _ = setup
    monkeypatch.setattr("gaime.ui.gun_tab.serial_ignored", lambda: False)
    FakeReader.instances[-1].on_state("needs_replug")
    tab1 = w.gun_tabs[0]
    tab1.refresh()
    assert not tab1.serial_fix_button.isHidden() and "numer seryjny" in tab1.status.text()
    monkeypatch.setattr("gaime.ui.gun_tab.serial_ignored", lambda: True)
    tab1.refresh()
    assert tab1.serial_fix_button.isHidden()


def test_serial_fix_button_runs_the_elevated_command(setup, monkeypatch):
    w, eng, _, _ = setup
    calls = []
    monkeypatch.setattr("gaime.ui.gun_tab.run_elevated", lambda exe, args: calls.append((exe, args)) or True)
    w.gun_tabs[0].fix_serial()
    assert calls and "IgnoreHWSerNum2E2C0631" in calls[0][1]


def test_pause_button_toggles_cursor_pause(setup):
    w, eng, _, _ = setup
    w.refresh()
    assert w.pause_button.text() == "Wstrzymaj kursor"
    w.pause_button.click()
    assert eng.is_paused_by("user") and w.pause_button.text() == "Wznów kursor"
    w.pause_button.click()
    assert not eng.paused and w.pause_button.text() == "Wstrzymaj kursor"


# --- camera tab: stable stream readout + device information ----------------------------------------
def test_camera_stream_values_have_fixed_width(app):
    import numpy as np
    from gaime.ui.camera_tab import CameraTab
    clock = iter([0.0, 0.5, 1.0])
    cam = CameraTab(clock=lambda: next(clock))
    widths = set()
    for level in (5, 120, 255):
        cam.show_stats(4, 2, np.full((2, 8), level, dtype=np.uint8))
        widths.add(tuple(len(cam.stream_values[k].text()) for k in ("fps", "frames", "brightness", "rows")))
    assert len(widths) == 1  # numbers change, but the text never shifts
    assert cam.stream_values["fps"].text().strip() == "2.0"
    assert all(not v.text().startswith(" ") for v in cam.stream_values.values())  # one left-aligned column
    assert cam.stream_values["uniform"].text() == "tak (obraz testowy)"


def test_camera_report_is_read_once_and_reread_on_request(app):
    from gaime.ui.camera_tab import CameraTab
    from gaime.usb_info import UsbRead
    from tests.data_gaime_descriptors import CONFIG, DEVICE
    reads = []

    class Dev:
        def id(self):
            return rb"\\?\usb#vid_2e2c&pid_0631&mi_03#6&2211fd28&0&0003#{e5323777-f976-4f5b-9b55-b94699c46e44}"

        def videoFormats(self):
            return []

    cam = CameraTab(read_usb=lambda port: reads.append(port) or UsbRead(DEVICE, CONFIG, {2: "GAIME v1"}, 2),
                    windows_info=lambda iid: {"service": "usbvideo", "instance_id": iid})
    cam.populate([(PORT, Dev())])
    cam.show_report(PORT, Dev())
    cam.show_report(PORT, Dev())
    assert reads == [PORT]
    text = cam.report.toPlainText()
    assert "GAIME v1" in text and "usbvideo" in text and r"USB\VID_2E2C&PID_0631&MI_03" in text
    cam.reread()
    assert reads == [PORT, PORT]


def test_camera_resolution_list_follows_the_camera_and_is_saved(app):
    from types import SimpleNamespace
    from gaime.config import Config
    from gaime.ui.camera_tab import CameraTab
    from tests.test_camera import GUN_FORMATS
    cfg, saves, restarts = Config(), [], []
    cam = CameraTab(engine=SimpleNamespace(config=cfg, slot_for_port=lambda p: None), save_config=lambda: saves.append(1))
    cam.restart = lambda: restarts.append(1)
    cam.fill_resolutions(GUN_FORMATS)
    items = [cam.resolution_combo.itemText(i) for i in range(cam.resolution_combo.count())]
    assert items == ["320×240 · do 30 kl/s", "640×360 · do 30 kl/s", "1280×720 · do 10 kl/s", "1920×1080 · do 5 kl/s"]
    assert cam.resolution_combo.currentText() == "640×360 · do 30 kl/s"
    cam.resolution_combo.setCurrentIndex(2)
    cam.resolution_chosen()
    assert cfg.camera_resolution == [1280, 720] and saves and restarts
    cam.fill_resolutions(GUN_FORMATS)
    assert cam.resolution_combo.currentText() == "1280×720 · do 10 kl/s"
    cam.fill_resolutions([])
    assert cam.resolution_combo.count() == 0 and not cam.resolution_combo.isEnabled()


# --- relative mouse option ---------------------------------------------------------------------------
def test_relative_controls_visible_only_for_cursor_output(setup):
    w = setup[0]
    tab1, tab2 = w.gun_tabs
    for tab in (tab1, tab2):
        tab._load_profile()
    assert tab1.relative_box.isVisibleTo(tab1.advanced) and not tab2.relative_box.isVisibleTo(tab2.advanced)
    assert tab1.relative_box.text() == "Mysz względna (gry DirectInput, np. ePSXe)"


def test_relative_checkbox_sets_mode_and_saves(setup):
    w, eng, _, saves = setup
    tab1 = w.gun_tabs[0]
    tab1._load_profile()
    assert not tab1.relative_scale.isEnabled()
    tab1.relative_box.setChecked(True)
    assert eng.config.cursor_relative is True and saves and tab1.relative_scale.isEnabled()
    tab1.relative_scale.setValue(2.5)
    assert eng.config.relative_scale == 2.5
    tab1.relative_box.setChecked(False)
    assert eng.config.cursor_relative is False


def test_relative_controls_follow_cursor_after_swap(setup):
    w, eng, _, _ = setup
    eng.set_cursor_mode(True, 1.8)
    tab1, tab2 = w.gun_tabs
    tab2._load_profile()
    tab2.output_combo.setCurrentIndex(tab2.output_combo.findData("cursor"))
    tab2.output_chosen()
    tab1.refresh()
    assert tab2.relative_box.isVisibleTo(tab2.advanced) and tab2.relative_box.isChecked()
    assert tab2.relative_scale.value() == 1.8 and not tab1.relative_box.isVisibleTo(tab1.advanced)


def test_tab_switch_after_swap_reloads_the_other_tab(setup):
    """Tab 2 takes the cursor; going back to tab 1 (vJoy now) hides the relative row and reloads its mapping."""
    w, eng, _, _ = setup
    tab1, tab2 = w.gun_tabs
    w.tabs.setCurrentWidget(tab2)
    tab2.refresh()
    tab2.output_combo.setCurrentIndex(tab2.output_combo.findData("cursor"))
    tab2.output_chosen()
    w.tabs.setCurrentWidget(tab1)  # refreshes the output list of the shown tab first
    tab1.refresh()
    assert eng.config.slots[0].output.startswith("vjoy:")
    assert not tab1.relative_row.isVisibleTo(tab1.advanced)
    shown = [tab1.combos["TRIGGER"].itemText(i) for i in range(tab1.combos["TRIGGER"].count())]
    tab1._load_profile()  # a fresh load for the vJoy output must show the same choices
    assert shown == [tab1.combos["TRIGGER"].itemText(i) for i in range(tab1.combos["TRIGGER"].count())]
    w.tabs.setCurrentWidget(tab2)
    tab2.refresh()
    assert tab2.relative_row.isVisibleTo(tab2.advanced)


def test_relative_row_follows_output_after_many_swaps(setup):
    w, eng, _, _ = setup
    tabs = w.gun_tabs
    for i in range(6):
        tab = tabs[i % 2]
        w.tabs.setCurrentWidget(tab)
        tab.refresh()
        spec = "cursor" if tab.profile.output != "cursor" else "vjoy:1"
        tab.output_combo.setCurrentIndex(tab.output_combo.findData(spec))
        tab.output_chosen()
        for other in tabs:
            w.tabs.setCurrentWidget(other)
            other.refresh()
            assert other.relative_row.isVisibleTo(other.advanced) == (other.profile.output == "cursor")


# --- turbo -----------------------------------------------------------------------------------
def test_turbo_checkbox_and_rate_are_a_draft_until_saved(setup):
    w, eng, _, saves = setup
    tab = w.gun_tabs[0]
    p = eng.config.slots[0]
    box = tab.turbo_boxes["TRIGGER"]
    assert box.text() == "Turbo" and box.isEnabled() and not box.isChecked() and tab.turbo_hz.value() == 15
    assert tab.turbo_hz.suffix() == " Hz" and (tab.turbo_hz.minimum(), tab.turbo_hz.maximum()) == (2, 30)
    saves.clear()
    box.setChecked(True)
    tab.turbo_hz.setValue(20)
    assert p.turbo == [] and p.turbo_hz == 15 and saves == [] and tab.save_button.isEnabled()
    tab.save_mapping()
    assert p.turbo == ["TRIGGER"] and p.turbo_hz == 20 and saves
    box.setChecked(False)
    tab.cancel_mapping()
    assert tab.turbo_boxes["TRIGGER"].isChecked() and p.turbo == ["TRIGGER"]


def test_turbo_unchecked_and_disabled_for_pause_offscreen_and_none(setup):
    w, eng, _, _ = setup
    tab = w.gun_tabs[0]
    for text in (sw.t("act.pause"), sw.t("act.offscreen"), sw.t("act.none")):
        choose(tab, "TRIGGER", "Mysz: lewy")
        tab.turbo_boxes["TRIGGER"].setChecked(True)
        choose(tab, "TRIGGER", text)
        box = tab.turbo_boxes["TRIGGER"]
        assert not box.isChecked() and not box.isEnabled(), text
        choose(tab, "TRIGGER", "Mysz: lewy")
        assert tab.turbo_boxes["TRIGGER"].isEnabled() and not tab.turbo_boxes["TRIGGER"].isChecked()
    tab.save_mapping()
    assert eng.config.slots[0].turbo == []


def test_turbo_checkbox_is_right_of_the_mapping_choice(setup):
    w = setup[0]
    tab = w.gun_tabs[0]
    tab.mapping_toggle.setChecked(True)
    w.show()
    QApplication.processEvents()
    try:
        cb, box = tab.combos["A"], tab.turbo_boxes["A"]
        assert box.mapTo(tab, box.rect().topLeft()).x() > cb.mapTo(tab, cb.rect().topRight()).x()
        assert abs(box.mapTo(tab, box.rect().center()).y() - cb.mapTo(tab, cb.rect().center()).y()) < 10
    finally:
        w.hide()


def test_window_opens_when_the_app_starts_paused(app, monkeypatch):
    monkeypatch.setattr("gaime.ui.settings_window.list_monitors", lambda: [PRIM, SEC])
    eng = Engine(Config(cursor_paused=True), FakeHidHide(), [FakeOutput(), StatusOutput()],
                 output_factory=fake_output_factory, find=lambda: [GUN], reader_factory=FakeReader,
                 monitors=lambda: [PRIM, SEC], vdesk=lambda: (0, 0, 3840, 1080), spawn=lambda fn: fn(),
                 key_driver=lambda p: None)
    eng.start()
    w = sw.SettingsWindow(eng, lambda: None, NoAutostart(), "x")
    try:
        assert "Ctrl+Shift+Q" in w._shared_note() and w.pause_button.text() == sw.t("pause.resume")
    finally:
        w.shutdown()


def test_tray_starts_paused(app, monkeypatch):
    from gaime.ui.tray import Tray
    monkeypatch.setattr("gaime.ui.settings_window.list_monitors", lambda: [PRIM, SEC])
    eng = Engine(Config(cursor_paused=True), FakeHidHide(), [FakeOutput(), StatusOutput()],
                 output_factory=fake_output_factory, find=lambda: [GUN], reader_factory=FakeReader,
                 monitors=lambda: [PRIM, SEC], vdesk=lambda: (0, 0, 3840, 1080), spawn=lambda fn: fn(),
                 key_driver=lambda p: None)
    eng.start()
    w = sw.SettingsWindow(eng, lambda: None, NoAutostart(), "x")
    try:
        tray = Tray(eng, w, app)
        assert "kursor wstrzymany" in tray.toolTip()
        tray.toggle_pause()
        assert not eng.paused and eng.config.cursor_paused is False
    finally:
        w.shutdown()


def test_reset_buttons_restore_default_timings_as_a_draft(setup):
    w, eng, _, saves = setup
    tab = w.gun_tabs[0]
    p = eng.config.slots[0]
    fields = {"offscreen_hold": (tab.hold, 50, 200), "offscreen_settle": (tab.settle, 30, 100),
              "turbo_hz": (tab.turbo_hz, 15, 25)}
    for key, (spin, default, other) in fields.items():
        button = tab.reset_buttons[key]
        assert button.text() == "Przywróć" and not button.isEnabled()
        assert str(default) in button.toolTip()
        spin.setValue(other)
        assert button.isEnabled()
    tab.save_mapping()
    assert (p.offscreen_hold_ms, p.offscreen_settle_ms, p.turbo_hz) == (200, 100, 25)
    saves.clear()
    for key, (spin, default, _o) in fields.items():
        tab.reset_buttons[key].click()
        assert spin.value() == default and not tab.reset_buttons[key].isEnabled()
    assert p.offscreen_hold_ms == 200 and saves == [] and tab.save_button.isEnabled()  # Save still needed
    tab.save_mapping()
    assert (p.offscreen_hold_ms, p.offscreen_settle_ms, p.turbo_hz) == (50, 30, 15)
    tab.hold.setValue(80)
    tab.cancel_mapping()
    assert tab.hold.value() == 50 and not tab.reset_buttons["offscreen_hold"].isEnabled()


def test_reset_buttons_sit_right_of_their_fields(setup):
    w = setup[0]
    tab = w.gun_tabs[0]
    tab.mapping_toggle.setChecked(True)
    w.show()
    QApplication.processEvents()
    try:
        spin, button = tab.hold, tab.reset_buttons["offscreen_hold"]
        assert button.mapTo(tab, button.rect().topLeft()).x() > spin.mapTo(tab, spin.rect().topRight()).x()
    finally:
        w.hide()


def test_reset_button_does_not_move_focus_to_the_next_field(setup):
    from PySide6.QtCore import Qt
    w = setup[0]
    tab = w.gun_tabs[0]
    w.show()
    w.activateWindow()
    QApplication.processEvents()
    try:
        tab.hold.setValue(80)
        tab.combos["A"].setFocus()
        QApplication.processEvents()
        for button in tab.reset_buttons.values():
            assert button.focusPolicy() == Qt.NoFocus
        tab.reset_buttons["offscreen_hold"].click()
        QApplication.processEvents()
        assert not tab.settle.hasFocus()
    finally:
        w.hide()


# --- aim smoothing ---------------------------------------------------------------------------------
def test_smoothing_controls_apply_at_once_per_tab(setup):
    w, eng, _, saves = setup
    tab1, tab2 = w.gun_tabs
    p = eng.config.slots[0]
    box, spin = tab1.smoothing_box, tab1.smoothing_strength
    assert box.text() == "Wygładzanie celownika" and not box.isChecked()
    assert (spin.minimum(), spin.maximum(), spin.value()) == (1, 10, 5) and not spin.isEnabled()
    saves.clear()
    box.setChecked(True)
    assert p.smoothing is True and spin.isEnabled() and saves and not tab1.save_button.isEnabled()
    spin.setValue(8)
    assert p.smoothing_strength == 8
    assert not tab2.smoothing_box.isChecked()
    eng.config.slots[1].smoothing, eng.config.slots[1].smoothing_strength = True, 3
    tab2._load_profile()
    assert tab2.smoothing_box.isChecked() and tab2.smoothing_strength.value() == 3


def test_reset_buttons_for_relative_sensitivity_and_smoothing_strength(setup):
    from PySide6.QtCore import Qt
    w, eng, _, saves = setup
    tab = w.gun_tabs[0]
    tab._load_profile()
    rel, sm = tab.relative_reset, tab.smoothing_reset
    for button, default in ((rel, "1,0"), (sm, "5")):
        assert button.text() == "Przywróć" and button.focusPolicy() == Qt.NoFocus
        assert button.toolTip() == f"Przywróć domyślne: {default}" and not button.isEnabled()
    tab.relative_box.setChecked(True)
    assert not rel.isEnabled()  # on, but already the default
    tab.relative_scale.setValue(2.5)
    assert rel.isEnabled()
    saves.clear()
    rel.click()
    assert eng.config.relative_scale == 1.0 and tab.relative_scale.value() == 1.0 and not rel.isEnabled() and saves
    tab.smoothing_box.setChecked(True)
    tab.smoothing_strength.setValue(9)
    assert sm.isEnabled()
    sm.click()
    assert eng.config.slots[0].smoothing_strength == 5 and not sm.isEnabled()
    tab.smoothing_strength.setValue(8)
    tab.smoothing_box.setChecked(False)
    assert not sm.isEnabled()  # off: nothing to reset


def test_relative_and_smoothing_rows_start_at_the_left_edge(setup):
    w = setup[0]
    tab = w.gun_tabs[0]
    tab.mapping_toggle.setChecked(True)
    w.show()
    QApplication.processEvents()
    try:
        label_x = tab.relative_box.mapTo(tab, tab.relative_box.rect().topLeft()).x()
        assert label_x < tab.port_combo.mapTo(tab, tab.port_combo.rect().topLeft()).x()  # not under the combos
        assert tab.smoothing_box.mapTo(tab, tab.smoothing_box.rect().topLeft()).x() == label_x
    finally:
        w.hide()


# --- ViGEm (Xbox pad) output ------------------------------------------------------------------------
def test_output_select_offers_xbox_pads_only_with_vigem(setup, monkeypatch):
    monkeypatch.setattr("gaime.ui.gun_tab.existing_devices", lambda: [1, 2])
    tab1 = setup[0].gun_tabs[0]
    tab1._load_profile()
    items = lambda: [tab1.output_combo.itemText(i) for i in range(tab1.output_combo.count())]
    assert "Pad Xbox 1" not in items()
    monkeypatch.setattr("gaime.ui.gun_tab.vigem_available", lambda: True)
    tab1._load_profile()
    assert items() == ["Kursor myszy", "vJoy Device 1", "vJoy Device 2", "Pad Xbox 1", "Pad Xbox 2"]


def test_choosing_an_xbox_pad_gives_the_pad_mapping_status_and_hint(setup, monkeypatch):
    monkeypatch.setattr("gaime.ui.gun_tab.vigem_available", lambda: True)
    w, eng, _, _ = setup
    tab1 = w.gun_tabs[0]
    tab1._load_profile()
    tab1.output_combo.setCurrentIndex(tab1.output_combo.findData("x360:1"))
    tab1.output_chosen()
    assert eng.config.slots[0].output == "x360:1"
    assert tab1.combos["TRIGGER"].currentText() == "Pad: A" and tab1.combos["PAUSE"].currentText() == "Pad: Start"
    eng.output(0).vjoy_status = "ok"
    tab1.refresh()
    assert "Pad Xbox" in tab1.output_status.text() and "gotowy" in tab1.output_status.text()
    texts = [tab1.combos["B"].itemText(i) for i in range(tab1.combos["B"].count())]
    assert "Pad: Y" in texts and "Strzał poza ekran" not in texts
    monkeypatch.setattr("gaime.ui.gun_tab.vigem_available", lambda: False)
    tab1._load_profile()
    assert tab1.output_combo.findData("x360:1") >= 0  # the output in use stays listed


def test_stick_choice_shown_only_for_xbox_pads_and_applied_at_once(setup, monkeypatch):
    monkeypatch.setattr("gaime.ui.gun_tab.vigem_available", lambda: True)
    w, eng, _, saves = setup
    tab1 = w.gun_tabs[0]
    tab1._load_profile()
    assert not tab1.stick_row.isVisibleTo(tab1.advanced)
    tab1.output_combo.setCurrentIndex(tab1.output_combo.findData("x360:1"))
    tab1.output_chosen()
    assert tab1.stick_row.isVisibleTo(tab1.advanced)
    items = [tab1.stick_combo.itemText(i) for i in range(tab1.stick_combo.count())]
    assert items == ["prawa", "lewa"] and tab1.stick_combo.currentData() == "right"
    saves.clear()
    tab1.stick_combo.setCurrentIndex(tab1.stick_combo.findData("left"))
    assert eng.config.slots[0].pad_stick == "left" and saves


def test_velocity_aiming_shown_only_for_xbox_pads_and_applied_at_once(setup, monkeypatch):
    monkeypatch.setattr("gaime.ui.gun_tab.vigem_available", lambda: True)
    w, eng, _, saves = setup
    tab1 = w.gun_tabs[0]
    tab1._load_profile()
    assert not tab1.velocity_row.isVisibleTo(tab1.advanced)
    tab1.output_combo.setCurrentIndex(tab1.output_combo.findData("x360:1"))
    tab1.output_chosen()
    assert tab1.velocity_row.isVisibleTo(tab1.advanced)
    assert not tab1.velocity_box.isChecked() and not tab1.velocity_scale.isEnabled() and not tab1.deadzone.isEnabled()
    assert tab1.velocity_scale.value() == 1.0 and tab1.deadzone.value() == 20
    saves.clear()
    tab1.velocity_box.setChecked(True)
    assert eng.config.slots[0].pad_velocity and saves and tab1.velocity_scale.isEnabled()
    assert not tab1.velocity_scale_reset.isEnabled() and not tab1.deadzone_reset.isEnabled()
    tab1.velocity_scale.setValue(2.5)
    tab1.deadzone.setValue(30)
    p = eng.config.slots[0]
    assert (p.pad_velocity_scale, p.pad_deadzone) == (2.5, 30)
    assert tab1.velocity_scale_reset.isEnabled() and tab1.deadzone_reset.isEnabled()
    tab1.velocity_scale_reset.click()
    tab1.deadzone_reset.click()
    assert (p.pad_velocity_scale, p.pad_deadzone) == (1.0, 20)


def test_gestures_shown_for_every_output_off_by_default_and_applied_at_once(setup, monkeypatch):
    monkeypatch.setattr("gaime.ui.gun_tab.vigem_available", lambda: True)
    w, eng, _, saves = setup
    tab1, tab2 = w.gun_tabs
    tab1._load_profile()
    assert tab1.gestures_row.isVisibleTo(tab1.advanced) and "strzałkę" in tab1.gestures_box.text()  # cursor: arrow keys
    tab2._load_profile()
    assert tab2.gestures_row.isVisibleTo(tab2.advanced) and "klawiaturze" in tab2.gestures_box.text()  # vJoy: arrow keys
    tab1.output_combo.setCurrentIndex(tab1.output_combo.findData("x360:1"))
    tab1.output_chosen()
    assert tab1.gestures_row.isVisibleTo(tab1.advanced) and "gałkę" in tab1.gestures_box.text()
    assert not tab1.gestures_box.isChecked() and not tab1.gesture_threshold.isEnabled()
    assert tab1.gesture_threshold.value() == 40
    saves.clear()
    tab1.gestures_box.setChecked(True)
    assert eng.config.slots[0].pad_gestures and saves and tab1.gesture_threshold.isEnabled()
    assert not tab1.gesture_threshold_reset.isEnabled()
    tab1.gesture_threshold.setValue(25)
    assert eng.config.slots[0].pad_gesture_pct == 25 and tab1.gesture_threshold_reset.isEnabled()
    tab1.gesture_threshold_reset.click()
    assert eng.config.slots[0].pad_gesture_pct == 40


def test_profile_file_save_and_load_from_the_tab(setup, monkeypatch, tmp_path):
    w, eng, _, saves = setup
    tab1 = w.gun_tabs[0]
    tab1._load_profile()
    path = str(tmp_path / "gra")
    monkeypatch.setattr("gaime.ui.gun_tab.QFileDialog.getSaveFileName", lambda *a, **k: (path, ""))
    monkeypatch.setattr("gaime.ui.gun_tab.QFileDialog.getOpenFileName", lambda *a, **k: (path + ".json", ""))
    monkeypatch.setattr("gaime.ui.gun_tab.vigem_available", lambda: True)
    choose(tab1, "B", "Strzał poza ekran")  # an unsaved edit is what the file gets
    tab1.save_profile_file()
    assert (tmp_path / "gra.json").exists() and "gra" in tab1.profile_note.text()
    tab1.cancel_mapping()
    assert eng.config.slots[0].mapping["B"].kind != "offscreen"
    saves.clear()
    tab1.load_profile_file()
    assert eng.config.slots[0].mapping["B"].kind == "offscreen" and saves  # applied at once
    assert not tab1.save_button.isEnabled() and "Wczytano" in tab1.profile_note.text()


def test_loading_a_wrong_file_shows_an_error_and_changes_nothing(setup, monkeypatch, tmp_path):
    w, eng, _, _ = setup
    tab1 = w.gun_tabs[0]
    bad = tmp_path / "x.json"
    bad.write_text("{}", encoding="utf-8")
    monkeypatch.setattr("gaime.ui.gun_tab.QFileDialog.getOpenFileName", lambda *a, **k: (str(bad), ""))
    before = dict(eng.config.slots[0].mapping)
    tab1.load_profile_file()
    assert "nie jest plik" in tab1.profile_note.text() and eng.config.slots[0].mapping == before


def _dialogs(monkeypatch, save_to=None, open_from=None):
    if save_to is not None:
        monkeypatch.setattr("gaime.ui.gun_tab.QFileDialog.getSaveFileName", lambda *a, **k: (str(save_to), ""))
    if open_from is not None:
        monkeypatch.setattr("gaime.ui.gun_tab.QFileDialog.getOpenFileName", lambda *a, **k: (str(open_from), ""))


def test_profile_buttons_sit_outside_the_mapping_panel(setup):
    w, _, _, _ = setup
    tab1 = w.gun_tabs[0]
    assert tab1.profile_save_button.text() == "Zapisz profil" and tab1.profile_load_button.text() == "Wczytaj profil"
    assert not tab1.mapping_group.isAncestorOf(tab1.profile_save_button)
    assert tab1.mapping_group.isAncestorOf(tab1.mapping_save_file_button)
    assert tab1.mapping_load_file_button.text() == "Wczytaj z pliku…"


def test_mapping_file_holds_only_the_mapping_and_loads_as_unsaved_edits(setup, monkeypatch, tmp_path):
    import json
    w, eng, _, saves = setup
    tab1 = w.gun_tabs[0]
    tab1._load_profile()
    path = tmp_path / "mapa.json"
    _dialogs(monkeypatch, save_to=path, open_from=path)
    choose(tab1, "B", "Strzał poza ekran")
    tab1.save_mapping_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["mapping"]["B"]["kind"] == "offscreen" and "output" not in data and "pad_velocity" not in data
    tab1.cancel_mapping()
    saves.clear()
    tab1.load_mapping_file()
    assert eng.config.slots[0].mapping["B"].kind != "offscreen" and not saves  # not applied yet
    assert tab1.save_button.isEnabled() and tab1.cancel_button.isEnabled() and "Zapisz" in tab1.mapping_note.text()
    tab1.save_mapping()
    assert eng.config.slots[0].mapping["B"].kind == "offscreen"


def test_mapping_loaded_from_a_full_profile_keeps_the_output(setup, monkeypatch, tmp_path):
    from gaime import profile_file as pf
    from gaime.config import Action, Profile, default_mapping
    w, eng, _, _ = setup
    tab1 = w.gun_tabs[0]
    tab1._load_profile()
    path = tmp_path / "pad.json"
    pad = Profile(output="x360:1", mapping={**default_mapping("x360:1"), "B": Action("key", "20")}, pad_velocity=True)
    pf.write(path, pf.export(pad, eng.config))
    _dialogs(monkeypatch, open_from=path)
    tab1.load_mapping_file()
    assert eng.config.slots[0].output == "cursor" and not eng.config.slots[0].pad_velocity
    assert tab1._draft["mapping"]["B"] == Action("key", "20") and "brak" in tab1.mapping_note.text()
    tab1.cancel_mapping()
    assert tab1._draft is None


def test_a_mapping_file_loaded_as_a_profile_changes_only_the_mapping(setup, monkeypatch, tmp_path):
    from gaime import profile_file as pf
    from gaime.config import Action, Profile, default_mapping
    w, eng, _, _ = setup
    tab1 = w.gun_tabs[0]
    eng.config.slots[0].smoothing = True
    path = tmp_path / "mapa.json"
    pf.write(path, pf.export_mapping(Profile(mapping={**default_mapping(), "A": Action("key", "41")})))
    _dialogs(monkeypatch, open_from=path)
    tab1.load_profile_file()
    p = eng.config.slots[0]
    assert p.mapping["A"] == Action("key", "41") and p.output == "cursor" and p.smoothing


def test_file_messages_hide_after_a_few_seconds(setup, monkeypatch, tmp_path):
    from gaime.ui import gun_tab
    w, _, _, _ = setup
    tab1 = w.gun_tabs[0]
    _dialogs(monkeypatch, save_to=tmp_path / "p.json")
    tab1.save_profile_file()
    timer = tab1.profile_note.property("hide_timer")
    assert tab1.profile_note.isVisibleTo(tab1) and timer.isActive() and timer.interval() == gun_tab.MESSAGE_S * 1000
    timer.timeout.emit()
    assert not tab1.profile_note.isVisibleTo(tab1)
    bad = tmp_path / "x.json"
    bad.write_text("{}", encoding="utf-8")
    _dialogs(monkeypatch, open_from=bad)
    tab1.load_mapping_file()
    timer = tab1.mapping_note.property("hide_timer")
    assert tab1.mapping_note.isVisibleTo(tab1.mapping_panel) and timer.interval() == gun_tab.WARNING_S * 1000


def test_start_minimized_box_next_to_autostart_saves_the_choice(setup):
    w, eng, _, saves = setup
    assert w.minimized_box.text() == "Uruchom zminimalizowany" and not w.minimized_box.isChecked()
    saves.clear()
    w.minimized_box.setChecked(True)
    assert eng.config.start_minimized and saves
    w.minimized_box.setChecked(False)
    assert not eng.config.start_minimized


def test_gesture_sweep_time_is_adjustable_with_a_reset(setup):
    w, eng, _, saves = setup
    tab1 = w.gun_tabs[0]
    tab1._load_profile()
    assert tab1.gesture_window.value() == 300 and not tab1.gesture_window.isEnabled()
    tab1.gestures_box.setChecked(True)
    saves.clear()
    tab1.gesture_window.setValue(500)
    assert eng.config.slots[0].pad_gesture_ms == 500 and saves and tab1.gesture_window_reset.isEnabled()
    tab1.gesture_window_reset.click()
    assert eng.config.slots[0].pad_gesture_ms == 300


def test_gesture_target_choice_for_xbox_pads_none_for_the_cursor(setup, monkeypatch):
    monkeypatch.setattr("gaime.ui.gun_tab.vigem_available", lambda: True)
    w, eng, _, saves = setup
    tab1 = w.gun_tabs[0]
    tab1._load_profile()
    assert not tab1.gesture_target.isVisibleTo(tab1.advanced)  # cursor: arrow keys, nothing to choose
    tab1.output_combo.setCurrentIndex(tab1.output_combo.findData("x360:1"))
    tab1.output_chosen()
    assert tab1.gesture_target.isVisibleTo(tab1.advanced) and tab1.gesture_target.currentData() == "stick"
    items = [tab1.gesture_target.itemText(i) for i in range(tab1.gesture_target.count())]
    assert items == ["przeciwną gałkę", "krzyżak (d-pad)"]
    tab1.gestures_box.setChecked(True)
    saves.clear()
    tab1.gesture_target.setCurrentIndex(tab1.gesture_target.findData("dpad"))
    assert eng.config.slots[0].pad_gesture_target == "dpad" and saves


def test_language_combo_is_alphabetical_with_native_names(setup):
    w, _, _, _ = setup
    items = [w.lang_combo.itemText(i) for i in range(w.lang_combo.count())]
    assert items == ["English", "Polski"] and w.lang_combo.currentData() == "pl"


def test_gun_status_header_follows_the_language(setup):
    from gaime import i18n
    w, _, _, _ = setup
    tab1 = w.gun_tabs[0]
    tab1.refresh()
    assert "<b>Pistolet 1</b>" in tab1.status.text()
    i18n.set_language("en")
    try:
        tab1.refresh()
        assert "<b>Light gun 1</b>" in tab1.status.text()
    finally:
        i18n.set_language("pl")


def test_calibration_test_button_only_for_a_calibration_on_the_game_monitor(setup, monkeypatch):
    w, eng, _, saves = setup
    tab1, tab2 = w.gun_tabs
    tab1.refresh()
    assert tab1.cal_test_button.text() == "Test kalibracji" and tab1.cal_test_button.isEnabled()
    opened = []

    class FakeWindow:
        def __init__(self, engine, port, mon, on_done, test_only=None, smoothing=False, smoothing_strength=5):
            opened.append((mon, test_only, smoothing, smoothing_strength))
            self.on_done = on_done
    monkeypatch.setattr("gaime.ui.gun_tab.CalibrationWindow", FakeWindow)
    before = [row[:] for row in eng.config.slots[0].calibration]
    p = eng.config.slots[0]
    tab1.start_calibration_test()
    assert opened == [(PRIM, p.calibration, p.smoothing, p.smoothing_strength)]  # starts from the tab's smoothing
    tab1.cal_window.on_done(None)
    assert tab1.cal_window is None and eng.config.slots[0].calibration == before
    w.monitor_combo.setCurrentIndex(w.monitor_combo.findData(SEC.device))
    w.game_monitor_chosen()  # moved over proportionally: not a calibration made there
    tab1.refresh()
    assert not tab1.cal_test_button.isEnabled()
    tab2.refresh()
    assert not tab2.cal_test_button.isEnabled()  # no gun / no calibration


def test_vjoy_gesture_target_arrows_or_buttons_with_a_red_warning_below_9_buttons(setup):
    w, eng, _, saves = setup
    eng.assign(1, PORT)
    tab2 = w.gun_tabs[1]
    tab2._load_profile()
    tab2.refresh()
    assert tab2.gesture_target.isVisibleTo(tab2.advanced) and tab2.gesture_target.currentData() == "arrows"
    items = [tab2.gesture_target.itemText(i) for i in range(tab2.gesture_target.count())]
    assert items == ["strzałki na klawiaturze", "przyciski joysticka 6–9 (↑ ↓ ← →)"]
    tab2.gestures_box.setChecked(True)
    saves.clear()
    tab2.gesture_target.setCurrentIndex(tab2.gesture_target.findData("buttons"))
    assert eng.config.slots[1].vjoy_gesture_target == "buttons" and saves
    assert eng.config.slots[1].pad_gesture_target == "stick"
    out = eng.output(1)
    out.buttons = 8
    tab2.refresh()
    assert tab2.gesture_buttons_warning.isVisibleTo(tab2.advanced)
    assert "co najmniej 9" in tab2.gesture_buttons_warning.text()
    out.buttons = 9
    tab2.refresh()
    assert not tab2.gesture_buttons_warning.isVisibleTo(tab2.advanced)
    out.buttons = 8
    tab2.gesture_target.setCurrentIndex(tab2.gesture_target.findData("arrows"))
    tab2.refresh()
    assert not tab2.gesture_buttons_warning.isVisibleTo(tab2.advanced)  # arrows need no joystick buttons


def admin_window(setup, autostart, elevated=False, restart=lambda: True, answer=True):
    _, eng, _, saves = setup
    w = sw.SettingsWindow(eng, lambda: saves.append(1), autostart, "x", on_restart_elevated=restart,
                          is_elevated=lambda: elevated)
    w._ask = lambda text: answer
    return w, eng, saves


def test_run_as_admin_box_saves_and_offers_a_restart(setup):
    restarts = []
    w, eng, saves = admin_window(setup, NoAutostart(), restart=lambda: restarts.append(1) or True)
    assert w.admin_box.text() == "Uruchamiaj jako administrator" and not w.admin_box.isChecked()
    saves.clear()
    w.admin_box.setChecked(True)
    assert eng.config.run_as_admin and saves and restarts == [1]
    w.admin_box.setChecked(False)
    assert not eng.config.run_as_admin and restarts == [1]  # no restart offered when turning it off


def test_run_as_admin_no_restart_when_already_elevated_and_a_note_when_uac_declined(setup):
    restarts = []
    w, eng, _ = admin_window(setup, NoAutostart(), elevated=True, restart=lambda: restarts.append(1) or True)
    w.admin_box.setChecked(True)
    assert restarts == []
    eng.config.run_as_admin = False
    w2, _, _ = admin_window(setup, NoAutostart(), restart=lambda: False)
    w2.admin_box.setChecked(True)
    assert not w2.admin_note.isHidden() and "administratora" in w2.admin_note.text()


def test_autostart_follows_the_admin_option_and_reverts_when_uac_is_declined(setup):
    auto = NoAutostart()
    w, eng, _ = admin_window(setup, auto, answer=False)
    w.autostart_box.setChecked(True)
    assert auto.calls == [(True, False, False)]  # normal Run entry
    w.admin_box.setChecked(True)
    assert auto.calls[-1] == (True, True, False)  # switched to the administrator task
    auto.ok = False
    w.admin_box.setChecked(False)  # the task cannot be removed: stay as it was
    assert eng.config.run_as_admin and w.admin_box.isChecked() and not w.admin_note.isHidden()
    w.autostart_box.setChecked(False)
    assert w.autostart_box.isChecked()  # could not be turned off: the box shows the real state


def test_mapping_panel_is_folded_by_default_and_folds_in_every_tab(setup):
    w, eng, _, saves = setup
    tab1, tab2 = w.gun_tabs
    assert not eng.config.mapping_shown and not tab1.mapping_panel.isVisibleTo(tab1)
    assert tab1.mapping_toggle.text() == "Mapowanie przycisków ▸"
    saves.clear()
    tab1.mapping_toggle.setChecked(True)
    assert eng.config.mapping_shown and saves
    assert tab1.mapping_panel.isVisibleTo(tab1) and tab2.mapping_panel.isVisibleTo(tab2)
    assert tab2.mapping_toggle.isChecked() and tab1.mapping_toggle.text() == "Mapowanie przycisków ◂"
    tab2.mapping_toggle.setChecked(False)
    assert not tab1.mapping_panel.isVisibleTo(tab1) and not eng.config.mapping_shown


def test_folded_mapping_button_tells_about_unsaved_changes(setup):
    w, _, _, _ = setup
    tab1 = w.gun_tabs[0]
    tab1._load_profile()
    tab1.hold.setValue(80)  # a draft edit
    tab1.refresh()
    assert tab1.mapping_unsaved.isVisibleTo(tab1) and "niezapisane" not in tab1.mapping_toggle.text()
    tab1.cancel_mapping()
    tab1.refresh()
    assert not tab1.mapping_unsaved.isVisibleTo(tab1)


def test_aiming_options_live_in_the_advanced_window_with_a_summary(setup):
    w, eng, _, _ = setup
    tab1 = w.gun_tabs[0]
    tab1._load_profile()
    assert tab1.advanced.isAncestorOf(tab1.smoothing_box) and tab1.advanced.isAncestorOf(tab1.gestures_box)
    assert not tab1.advanced.isVisible() and tab1.advanced_button.text() == "Zaawansowane…"
    tab1.refresh()
    assert tab1.advanced_summary.full_text() == "bez dodatkowych opcji"
    tab1.smoothing_box.setChecked(True)
    tab1.gestures_box.setChecked(True)
    tab1.refresh()
    assert tab1.advanced_summary.full_text() == "gesty · wygładzanie 5"
    tab1.show_advanced()
    assert tab1.advanced.isVisible()
    tab1.advanced.accept()


def test_program_options_live_in_their_own_window(setup):
    w, _, _, _ = setup
    for box in (w.autostart_box, w.minimized_box, w.admin_box, w.notify_box, w.lang_combo, w.hotkey_label):
        assert w.program_dialog.isAncestorOf(box)
    assert not w.program_dialog.isAncestorOf(w.pause_button) and not w.program_dialog.isAncestorOf(w.monitor_combo)
    assert w.program_button.text() == "Ustawienia…"


def test_folding_the_mapping_shrinks_the_window_back(setup):
    w, _, _, _ = setup
    tab1 = w.gun_tabs[0]
    w.show()
    QApplication.processEvents()
    try:
        w.resize(w.sizeHint().width(), w.height())
        QApplication.processEvents()
        folded, height = w.width(), w.height()
        tab1.mapping_toggle.setChecked(True)
        QApplication.processEvents()
        assert w.width() > folded
        tab1.mapping_toggle.setChecked(False)
        QApplication.processEvents()
        assert w.width() == folded and w.minimumSizeHint().width() <= folded
        # the mapping button sits right of the Advanced button, at the column's right edge
        b, a = tab1.mapping_toggle, tab1.advanced_button
        assert b.mapTo(tab1, b.rect().topLeft()).x() > a.mapTo(tab1, a.rect().topRight()).x()
    finally:
        w.hide()


def test_a_long_advanced_summary_stays_on_one_line(setup):
    w, eng, _, _ = setup
    tab1 = w.gun_tabs[0]
    tab1._load_profile()
    w.show()
    QApplication.processEvents()
    try:
        row_height = tab1.advanced_button.height()
        before = tab1.advanced_summary.height()
        tab1.relative_box.setChecked(True)
        tab1.smoothing_box.setChecked(True)
        tab1.gestures_box.setChecked(True)
        tab1.refresh()
        QApplication.processEvents()
        assert tab1.advanced_summary.height() == before and tab1.advanced_button.height() == row_height
        assert "ruch względny" in tab1.advanced_summary.toolTip()
    finally:
        w.hide()


def test_camera_tab_widens_the_window_only_while_shown(setup):
    import numpy as np
    w, _, _, _ = setup
    w.show()
    QApplication.processEvents()
    try:
        w.resize(w.sizeHint().width(), w.height())
        QApplication.processEvents()
        narrow = w.width()
        w.tabs.setCurrentWidget(w.camera_tab)
        QApplication.processEvents()
        QApplication.processEvents()
        assert w.width() == narrow  # information folded: the preview alone fits the gun tabs' width
        w.camera_tab.info_toggle.setChecked(True)
        w.camera_tab.show_stats(1920, 1080, np.full((360, 640), 255, dtype=np.uint8))  # wide values
        QApplication.processEvents()
        QApplication.processEvents()
        assert w.width() > narrow
        w.camera_tab.info_toggle.setChecked(False)
        QApplication.processEvents()
        QApplication.processEvents()
        assert w.width() == narrow
        w.camera_tab.info_toggle.setChecked(True)
        w.tabs.setCurrentWidget(w.gun_tabs[0])
        QApplication.processEvents()
        QApplication.processEvents()
        assert w.width() == narrow and w.minimumSizeHint().width() <= narrow
    finally:
        w.hide()


def test_camera_information_is_folded_by_default_and_remembered(setup):
    w, eng, _, saves = setup
    cam = w.camera_tab
    assert not eng.config.camera_info_shown and not cam.info_panel.isVisibleTo(cam)
    assert cam.info_toggle.text() == "Informacje o kamerze ▸"
    assert cam.info_panel.isAncestorOf(cam.report) and not cam.info_panel.isAncestorOf(cam.stream_values["fps"])
    assert cam.stream_values["fps"].isVisibleTo(cam)  # the stream readout stays under the preview
    saves.clear()
    cam.info_toggle.setChecked(True)
    assert eng.config.camera_info_shown and saves and cam.info_panel.isVisibleTo(cam)
    assert cam.info_toggle.text() == "Informacje o kamerze ◂"


def test_window_keeps_the_width_the_user_gave_it(setup):
    w = setup[0]
    w.show()
    QApplication.processEvents()
    try:
        w._extra_width = 150  # the user widened the window by 150 px
        w._fit_width()
        wide = w.width()
        assert wide >= w._content_width() + 150
        w.tabs.setCurrentWidget(w.camera_tab)
        QApplication.processEvents()
        QApplication.processEvents()
        w.tabs.setCurrentWidget(w.gun_tabs[0])
        QApplication.processEvents()
        QApplication.processEvents()
        assert w.width() == wide
        w.isMaximized = lambda: True  # the offscreen platform cannot maximize
        w._extra_width = 0
        w._fit_width()
        assert w.width() == wide  # a maximized window is left alone
    finally:
        w.hide()


def test_mapping_timings_sit_under_grey_section_headings(setup):
    tab1 = setup[0].gun_tabs[0]
    assert tab1.timing_headers["offscreen.section"].text() == "Strzał poza ekran"
    assert list(tab1.timing_headers) == ["offscreen.section"]  # one turbo option: no heading of its own
    form = tab1.mapping_group.layout()
    labels = [form.itemAt(i, form.ItemRole.LabelRole).widget().text() for i in range(form.rowCount())
              if form.itemAt(i, form.ItemRole.LabelRole) is not None and form.itemAt(i, form.ItemRole.LabelRole).widget()]
    assert labels.index("przytrzymanie:") < labels.index("odczekanie:") < labels.index("Prędkość turbo:")
    assert "#888" in tab1.timing_headers["offscreen.section"].styleSheet()  # grey heading, normal labels


def test_bottom_rows_dependencies_beside_settings_about_beside_hint(setup):
    w = setup[0]
    from gaime.ui.about import AboutDialog
    from PySide6.QtWidgets import QHBoxLayout
    assert not w.program_dialog.isAncestorOf(w.dependencies_button)
    assert w.dependencies_button.text() == "Programy i sterowniki…"
    assert not hasattr(AboutDialog(), "dependencies_button")
    row = next(lay for lay in w.findChildren(QHBoxLayout) if lay.indexOf(w.program_button) >= 0)
    assert row.indexOf(w.dependencies_button) == row.indexOf(w.program_button) + 1  # where About was
    hint_row = next(lay for lay in w.findChildren(QHBoxLayout) if lay.indexOf(w.hint) >= 0)
    assert hint_row.indexOf(w.about_button) == hint_row.count() - 1  # right edge of the hint line
    assert w.about_button.text() == "O programie"


def test_release_button_short_text_full_tooltip(setup):
    w, eng = setup[0], setup[1]
    w.refresh()
    assert w.release_button.text() == "Oddaj pistolet" and w.release_button.toolTip() == "Oddaj pistolet Windows"


def test_program_name_in_window_and_about_titles(setup):
    w = setup[0]
    from gaime.ui.about import AboutDialog
    from PySide6.QtWidgets import QLabel
    assert w.windowTitle() == "GAIME Lightgun Configurator"
    dlg = AboutDialog()
    assert dlg.windowTitle() == "O programie GAIME Lightgun Configurator"
    assert any("GAIME Lightgun Configurator" in lb.text() for lb in dlg.findChildren(QLabel))
