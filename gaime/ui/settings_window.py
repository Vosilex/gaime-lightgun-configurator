from typing import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QTabWidget, QVBoxLayout, QWidget)

from gaime.config import SLOT_COUNT, apply_game_monitor
from gaime.geometry import list_monitors, same_screen
from gaime.hotkey import DEFAULT_HOTKEY, hotkey_text, valid_hotkey, win_mods_from_qt
from gaime.i18n import LANGUAGE_NAMES, current, languages_sorted, t
from gaime.ui.assets import app_icon
from gaime.ui.gun_tab import GunTab
from gaime.ui.widgets import RefreshingComboBox


class HotkeyDialog(QDialog):
    """Captures a key combination with at least one modifier."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("hotkey.title"))
        self.result_hotkey: tuple[int, int] | None = None
        lay = QVBoxLayout(self)
        self.prompt = QLabel(t("hotkey.prompt"))
        lay.addWidget(self.prompt)
        self.preview = QLabel("")
        self.preview.setStyleSheet("font-weight:bold;font-size:14pt;")
        lay.addWidget(self.preview)
        cancel = QPushButton(t("cancel"))
        cancel.setFocusPolicy(Qt.NoFocus)
        cancel.clicked.connect(self.reject)
        lay.addWidget(cancel)

    def keyPressEvent(self, e):
        mods, vk = win_mods_from_qt(e.modifiers()), e.nativeVirtualKey()
        if valid_hotkey(mods, vk):
            self.result_hotkey = (mods, vk)
            self.accept()
        elif mods:
            self.preview.setText(hotkey_text(mods, 0).rstrip("VK 0x00").rstrip("+") + "+…")


class SettingsWindow(QWidget):
    """Tabs 'Pistolet 1', 'Pistolet 2', 'Kamera' + settings shared by the whole program below them."""

    def __init__(self, engine, save_config: Callable[[], None], autostart_api, autostart_cmd: str,
                 on_language: Callable[[str], None] = lambda code: None,
                 on_hotkey: Callable[[int, int], bool] = lambda mods, vk: True):
        super().__init__()
        self.engine, self.save_config = engine, save_config
        self.autostart, self.autostart_cmd = autostart_api, autostart_cmd
        self.on_language = on_language
        self.on_hotkey = on_hotkey
        self.status_note_key = ""
        self.setWindowTitle(t("settings.title"))
        self.setWindowIcon(app_icon())
        self.resize(560, 700)
        root = QVBoxLayout(self)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        self.gun_tabs = [GunTab(engine, i, save_config, note=self._shared_note) for i in range(SLOT_COUNT)]
        for i, tab in enumerate(self.gun_tabs):
            self.tabs.addTab(tab, t("tab.gun_n", n=i + 1))
        from gaime.ui.camera_tab import CameraTab
        self.camera_tab = CameraTab(engine, save_config=save_config)
        self.tabs.addTab(self.camera_tab, t("tab.camera"))
        self.tabs.setCurrentIndex(min(max(engine.config.last_tab, 0), self.tabs.count() - 1))
        self.tabs.currentChanged.connect(self._tab_changed)

        bottom = QHBoxLayout()
        self.autostart_box = QCheckBox(t("autostart"))
        self.autostart_box.setChecked(self.autostart.is_enabled())
        self.autostart_box.toggled.connect(self.autostart_toggled)
        bottom.addWidget(self.autostart_box)
        self.minimized_box = QCheckBox(t("start_minimized"))
        self.minimized_box.setToolTip(t("start_minimized.tip"))
        self.minimized_box.setChecked(self.engine.config.start_minimized)
        self.minimized_box.toggled.connect(self.start_minimized_toggled)
        bottom.addWidget(self.minimized_box)
        self.notify_box = QCheckBox(t("notifications_off"))
        self.notify_box.setChecked(not self.engine.config.notifications)
        self.notify_box.toggled.connect(self.notifications_toggled)
        bottom.addWidget(self.notify_box)
        bottom.addStretch(1)
        root.addLayout(bottom)
        mon_row = QHBoxLayout()
        mon_row.addWidget(QLabel(t("game_monitor")))
        self.monitor_combo = RefreshingComboBox(on_open=self._fill_monitors)  # re-read monitors when opened
        self.monitor_combo.activated.connect(lambda _i: self.game_monitor_chosen())
        mon_row.addWidget(self.monitor_combo, 1)
        root.addLayout(mon_row)
        self._fill_monitors()
        self._watch_monitors()
        self._monitor_timer.start()  # once at start: Windows may have renumbered the displays since last time
        bottom2 = QHBoxLayout()
        bottom2.addWidget(QLabel(t("language")))
        self.lang_combo = QComboBox()
        for code in languages_sorted():  # alphabetical, each name in its own language
            self.lang_combo.addItem(LANGUAGE_NAMES[code], code)
        self.lang_combo.setCurrentIndex(max(self.lang_combo.findData(current()), 0))
        self.lang_combo.activated.connect(lambda _i: self.on_language(self.lang_combo.currentData()))
        bottom2.addWidget(self.lang_combo)
        bottom2.addStretch(1)
        self.release_button = QPushButton()
        self.release_button.clicked.connect(self.toggle_release)
        bottom2.addWidget(self.release_button)
        root.addLayout(bottom2)
        hk = QHBoxLayout()
        hk.addWidget(QLabel(t("hotkey.label")))
        self.hotkey_label = QLabel()
        self.hotkey_label.setStyleSheet("font-weight:bold;")
        hk.addWidget(self.hotkey_label)
        change = QPushButton(t("hotkey.change"))
        change.clicked.connect(self.change_hotkey)
        hk.addWidget(change)
        reset = QPushButton(t("hotkey.reset"))
        reset.clicked.connect(lambda: self.apply_hotkey(*DEFAULT_HOTKEY))
        hk.addWidget(reset)
        self.pause_button = QPushButton()
        self.pause_button.clicked.connect(self.toggle_pause)
        hk.addWidget(self.pause_button)
        hk.addStretch(1)
        about = QPushButton(t("tray.about"))
        about.clicked.connect(self.show_about)
        hk.addWidget(about)
        root.addLayout(hk)
        self.hint = QLabel()
        self.hint.setStyleSheet("color:#888;")
        root.addWidget(self.hint)
        self._update_hotkey_texts()

        self._timer = QTimer(self, interval=33, timeout=self.refresh)
        self._timer.start()
        self.refresh()

    def _fill_monitors(self) -> None:
        self._monitors = list_monitors()
        self.monitor_combo.blockSignals(True)
        self.monitor_combo.clear()
        for m in self._monitors:
            suffix = f"  {t('primary')}" if m.primary else ""
            self.monitor_combo.addItem(f"{m.device}  {m.w}x{m.h}{suffix}", m.device)
        cur, _ = self.engine.monitor_for(0)
        self.monitor_combo.setCurrentIndex(max(self.monitor_combo.findData(cur.device), 0))
        self.monitor_combo.blockSignals(False)

    def _watch_monitors(self) -> None:
        """React to monitors being plugged in / out or changing resolution, even while the window is hidden."""
        app = QGuiApplication.instance()
        self._monitor_timer = QTimer(self, singleShot=True, interval=700, timeout=self.sync_game_monitor)
        self._screen_slots: list = []  # (screen, slot) pairs, disconnected in shutdown()
        self._screens_removed_slot = None
        self._watching = False
        if app is None:
            return
        app.screenAdded.connect(self._screen_added)
        self._watching = True
        self._screens_removed_slot = lambda _s: self._monitor_timer.start()
        app.screenRemoved.connect(self._screens_removed_slot)
        for screen in app.screens():
            self._screen_added(screen, start=False)

    def _screen_added(self, screen, start: bool = True) -> None:
        slot = lambda _g: self._monitor_timer.start()  # noqa: E731
        screen.geometryChanged.connect(slot)
        self._screen_slots.append((screen, slot))
        if start:
            self._monitor_timer.start()  # debounced: Windows reports the new layout a moment later

    def _unwatch_monitors(self) -> None:
        if not self._watching:
            return  # already disconnected (shutdown can run twice)
        self._watching = False
        app = QGuiApplication.instance()
        for screen, slot in self._screen_slots:
            try:
                screen.geometryChanged.disconnect(slot)
            except (RuntimeError, TypeError):
                pass  # screen already gone
        self._screen_slots = []
        if app is not None:
            for signal, slot in ((app.screenAdded, self._screen_added), (app.screenRemoved, self._screens_removed_slot)):
                try:
                    if slot is not None:
                        signal.disconnect(slot)
                except (RuntimeError, TypeError):
                    pass
        self._screens_removed_slot = None
        self._monitor_timer.stop()

    def sync_game_monitor(self) -> None:
        """If the game monitor is gone or changed, switch to the same screen's new mode, else to the primary."""
        monitors = list_monitors()
        gm = self.engine.config.game_monitor
        if monitors and gm is not None and gm not in monitors:
            new = next((m for m in monitors if same_screen(m, gm)), None)                 or next((m for m in monitors if m.primary), monitors[0])
            apply_game_monitor(self.engine.config, new)
            for i in range(len(self.gun_tabs)):
                self.engine.profile_changed(i)
            self.save_config()
        self._fill_monitors()

    def game_monitor_chosen(self) -> None:
        """One game monitor for all tabs: each tab switches to its calibration for it (or moves its newest one)."""
        new = next((m for m in self._monitors if m.device == self.monitor_combo.currentData()), None)
        if new is None or new == self.engine.config.game_monitor:
            return
        apply_game_monitor(self.engine.config, new)
        for i in range(len(self.gun_tabs)):
            self.engine.profile_changed(i)  # releases held outputs, rebuilds mappers for the new monitor
        self.save_config()

    def _tab_changed(self, index: int) -> None:
        self.engine.config.last_tab = index
        self.save_config()
        self._refresh_outputs()

    def _refresh_outputs(self) -> None:
        """Re-read the vJoy device list for the shown gun tab (a device may have been enabled meanwhile)."""
        tab = self.tabs.currentWidget()
        if tab in self.gun_tabs:
            tab._fill_outputs()

    def showEvent(self, e) -> None:
        super().showEvent(e)
        self._fill_monitors()
        self._refresh_outputs()

    # shared ----------------------------------------------------------------------------------
    def _shared_note(self) -> str:
        """Extra status lines shown in every gun tab (release / pause)."""
        note = f"<br><span style='color:#888'>{t(self.status_note_key)}</span>" if self.status_note_key else ""
        if self.engine.paused:
            note += f"<br><span style='color:#f9a825'>{t('paused_user', hotkey=hotkey_text(*self.engine.config.pause_hotkey))}</span>"
        return note

    def _update_hotkey_texts(self) -> None:
        text = hotkey_text(*self.engine.config.pause_hotkey)
        self.hotkey_label.setText(text)
        self.hint.setText(t("hotkey.hint", hotkey=text))

    def apply_hotkey(self, mods: int, vk: int) -> bool:
        """Register the new pause shortcut; on failure (taken by another program) keep the old one."""
        if not valid_hotkey(mods, vk):
            return False
        if not self.on_hotkey(mods, vk):
            self._warning = QMessageBox(QMessageBox.Warning, t("hotkey.title"),
                                        t("hotkey.taken", hotkey=hotkey_text(mods, vk)), parent=self)
            self._warning.open()  # non-blocking
            return False
        self.engine.config.pause_hotkey = [mods, vk]
        self.save_config()
        self._update_hotkey_texts()
        return True

    def change_hotkey(self) -> None:
        dlg = HotkeyDialog(self)
        if dlg.exec() and dlg.result_hotkey:
            self.apply_hotkey(*dlg.result_hotkey)

    def show_about(self) -> None:
        from gaime.ui.about import AboutDialog
        AboutDialog(self).exec()

    def start_minimized_toggled(self, on: bool) -> None:
        self.engine.config.start_minimized = on
        self.save_config()

    def notifications_toggled(self, off: bool) -> None:
        self.engine.config.notifications = not off
        self.save_config()

    def autostart_toggled(self, on: bool) -> None:
        if on:
            self.autostart.enable(self.autostart_cmd)
        else:
            self.autostart.disable()

    def toggle_release(self) -> None:
        if self.engine.released:
            self.engine.resume_guns()
            self.status_note_key = "note.taken"
        else:
            self.engine.release_guns()
            self.status_note_key = "note.released"

    def toggle_pause(self) -> None:
        self.engine.toggle_user_pause()
        self.refresh()

    def start_calibration(self, slot: int = 0) -> None:
        self.gun_tabs[slot].start_calibration()

    def shutdown(self) -> None:
        self._timer.stop()
        self._unwatch_monitors()
        self.camera_tab.stop()

    def refresh(self) -> None:
        self.release_button.setText(t("take") if self.engine.released else t("release"))
        self.pause_button.setText(t("pause.resume") if self.engine.is_paused_by("user") else t("pause.pause"))
        if not self.isVisible():
            return  # the window lives all the time in the tray app: no work while hidden
        self.monitor_combo.setEnabled(not self.engine.calibrating)  # no monitor change mid-calibration
        current_tab = self.tabs.currentWidget()
        for tab in self.gun_tabs:
            if tab is current_tab:
                tab.refresh()
