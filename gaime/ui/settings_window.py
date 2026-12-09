from typing import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QTabWidget, QVBoxLayout, QWidget)

from gaime import APP_NAME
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
                 on_hotkey: Callable[[int, int], bool] = lambda mods, vk: True,
                 on_restart_elevated: Callable[[], bool] | None = None, is_elevated: Callable[[], bool] | None = None):
        super().__init__()
        self._extra_width = 0  # how much wider than its content the user made the window
        self.engine, self.save_config = engine, save_config
        self.autostart, self.autostart_cmd = autostart_api, autostart_cmd
        self.on_restart_elevated = on_restart_elevated  # start an elevated instance and quit; False if UAC declined
        if is_elevated is None:
            from gaime.elevation import is_elevated
        self.is_elevated = is_elevated
        self._ask = lambda text: QMessageBox.question(self, APP_NAME, text) == QMessageBox.Yes
        self.on_language = on_language
        self.on_hotkey = on_hotkey
        self.status_note_key = ""
        self.setWindowTitle(t("settings.title"))
        self.setWindowIcon(app_icon())
        root = QVBoxLayout(self)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        self.gun_tabs = [GunTab(engine, i, save_config, note=self._shared_note, on_mapping_toggled=self.mapping_toggled)
                         for i in range(SLOT_COUNT)]
        for i, tab in enumerate(self.gun_tabs):
            self.tabs.addTab(tab, t("tab.gun_n", n=i + 1))
        from gaime.ui.camera_tab import CameraTab
        self.camera_tab = CameraTab(engine, save_config=save_config, on_info_toggled=lambda _on: self._refit_width())
        self.tabs.addTab(self.camera_tab, t("tab.camera"))
        self.tabs.setCurrentIndex(min(max(engine.config.last_tab, 0), self.tabs.count() - 1))
        self.tabs.currentChanged.connect(self._tab_changed)

        # options of the whole program: own window, opened from the bottom row
        self.program_dialog = QDialog(self)
        self.program_dialog.setWindowTitle(t("program.title"))
        prog = QVBoxLayout(self.program_dialog)
        bottom = QVBoxLayout()
        self.autostart_box = QCheckBox(t("autostart"))
        self.autostart_box.setChecked(self.autostart.is_on())
        self.autostart_box.toggled.connect(self.autostart_toggled)
        bottom.addWidget(self.autostart_box)
        self.minimized_box = QCheckBox(t("start_minimized"))
        self.minimized_box.setToolTip(t("start_minimized.tip"))
        self.minimized_box.setChecked(self.engine.config.start_minimized)
        self.minimized_box.toggled.connect(self.start_minimized_toggled)
        bottom.addWidget(self.minimized_box)
        self.admin_box = QCheckBox(t("run_as_admin"))
        self.admin_box.setToolTip(t("run_as_admin.tip"))
        self.admin_box.setChecked(self.engine.config.run_as_admin)
        self.admin_box.toggled.connect(self.run_as_admin_toggled)
        bottom.addWidget(self.admin_box)
        self.notify_box = QCheckBox(t("notifications_off"))
        self.notify_box.setChecked(not self.engine.config.notifications)
        self.notify_box.toggled.connect(self.notifications_toggled)
        bottom.addWidget(self.notify_box)
        prog.addLayout(bottom)
        self.admin_note = QLabel()  # start with Windows could not be changed (UAC declined)
        self.admin_note.setStyleSheet("color:#c62828;")
        self.admin_note.setWordWrap(True)
        self.admin_note.setVisible(False)
        prog.addWidget(self.admin_note)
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
        prog.addLayout(bottom2)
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
        hk.addStretch(1)
        prog.addLayout(hk)
        prog_close = QPushButton(t("close"))
        prog_close.clicked.connect(self.program_dialog.accept)
        prog.addWidget(prog_close, 0, Qt.AlignRight)

        actions = QHBoxLayout()  # main window: pause, give the gun back, settings, dependencies
        self.pause_button = QPushButton()
        self.pause_button.clicked.connect(self.toggle_pause)
        actions.addWidget(self.pause_button)
        self.release_button = QPushButton()
        self.release_button.clicked.connect(self.toggle_release)
        actions.addWidget(self.release_button)
        actions.addStretch(1)
        self.program_button = QPushButton(t("program.open"))
        self.program_button.clicked.connect(self.program_dialog.open)
        actions.addWidget(self.program_button)
        self.dependencies_button = QPushButton(t("dep.open"))  # other people's programs the program uses
        self.dependencies_button.clicked.connect(self.show_dependencies)
        actions.addWidget(self.dependencies_button)
        root.addLayout(actions)
        hint_row = QHBoxLayout()  # pause shortcut hint, About at the right edge
        self.hint = QLabel()
        self.hint.setStyleSheet("color:#888;")
        hint_row.addWidget(self.hint)
        hint_row.addStretch(1)
        self.about_button = QPushButton(t("tray.about"))
        self.about_button.clicked.connect(self.show_about)
        hint_row.addWidget(self.about_button)
        root.addLayout(hint_row)
        self._update_hotkey_texts()

        self._timer = QTimer(self, interval=33, timeout=self.refresh)
        self._timer.start()
        self.refresh()

    def mapping_toggled(self, on: bool) -> None:
        """The mapping panel folds in every gun tab at once; the window grows / shrinks sideways with it."""
        for tab in self.gun_tabs:
            tab.set_mapping_shown(on)
        self._refit_width()

    def _refit_width(self) -> None:
        self._fit_width()
        QTimer.singleShot(0, self._fit_width)  # again once Qt has laid out the shown / hidden panel

    def _content_width(self) -> int:
        for tab in [*self.gun_tabs, self.camera_tab]:  # hidden tabs too: the tab widget takes the widest page
            tab.layout().invalidate()
            tab.updateGeometry()
        self.tabs.updateGeometry()
        self.layout().invalidate()
        self.layout().activate()
        return max(self.sizeHint().width(), self.minimumSizeHint().width())

    def _fit_width(self) -> None:
        """Content width plus whatever the user widened the window by; a maximized window is left alone."""
        if not self.isVisible() or self.isMaximized() or self.isFullScreen():
            return
        want = self._content_width() + self._extra_width
        if want != self.width():
            self.resize(want, self.height())

    def resizeEvent(self, e) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(e)
        # spontaneous = done by the user (or Windows), not by our resize() / the layout growing the window
        if e.spontaneous() and self.isVisible() and not (self.isMaximized() or self.isFullScreen()):
            self._extra_width = max(0, e.size().width() - self._content_width())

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
        QTimer.singleShot(0, self._fit_width)  # the camera tab is wider: grow for it, shrink back for a gun tab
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

    def show_dependencies(self) -> None:
        from gaime.ui.dependencies_dialog import DependenciesDialog
        DependenciesDialog(self.engine, self).exec()

    def start_minimized_toggled(self, on: bool) -> None:
        self.engine.config.start_minimized = on
        self.save_config()

    def notifications_toggled(self, off: bool) -> None:
        self.engine.config.notifications = not off
        self.save_config()

    def _apply_autostart(self, on: bool) -> bool:
        ok = self.autostart.apply(on, self.engine.config.run_as_admin, self.autostart_cmd, self.is_elevated())
        self.admin_note.setText("" if ok else t("run_as_admin.task_failed"))
        self.admin_note.setVisible(not ok)
        return ok

    def autostart_toggled(self, on: bool) -> None:
        if not self._apply_autostart(on):
            self.autostart_box.blockSignals(True)
            self.autostart_box.setChecked(not on)
            self.autostart_box.blockSignals(False)

    def run_as_admin_toggled(self, on: bool) -> None:
        cfg = self.engine.config
        cfg.run_as_admin = on
        if self.autostart_box.isChecked() and not self._apply_autostart(True):  # switch Run entry <-> admin task
            cfg.run_as_admin = not on
            self._apply_autostart(True)  # keep the old way of starting with Windows
            self.admin_note.setText(t("run_as_admin.task_failed"))
            self.admin_note.setVisible(True)
            self.admin_box.blockSignals(True)
            self.admin_box.setChecked(not on)
            self.admin_box.blockSignals(False)
            return
        self.save_config()
        if on and not self.is_elevated() and self.on_restart_elevated is not None and self._ask(t("run_as_admin.restart")):
            if not self.on_restart_elevated():
                self.admin_note.setText(t("run_as_admin.declined"))
                self.admin_note.setVisible(True)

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
        released = self.engine.released
        self.release_button.setText(t("take.short") if released else t("release.short"))
        self.release_button.setToolTip(t("take") if released else t("release"))
        self.pause_button.setText(t("pause.resume") if self.engine.is_paused_by("user") else t("pause.pause"))
        if not self.isVisible():
            return  # the window lives all the time in the tray app: no work while hidden
        self.monitor_combo.setEnabled(not self.engine.calibrating)  # no monitor change mid-calibration
        current_tab = self.tabs.currentWidget()
        for tab in self.gun_tabs:
            if tab is current_tab:
                tab.refresh()
