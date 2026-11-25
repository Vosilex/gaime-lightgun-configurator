from typing import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QMessageBox, QPushButton, QSpinBox, QTabWidget, QVBoxLayout,
                               QWidget)

from gaime.calibration import retarget_homography
from gaime.config import Action
from gaime.constants import INPUTS
from gaime.geometry import list_monitors
from gaime.hotkey import DEFAULT_HOTKEY, hotkey_text, valid_hotkey, win_mods_from_qt
from gaime.i18n import LANGUAGE_NAMES, LANGUAGES, current, t
from gaime.ui.assets import app_icon
from gaime.ui.calibration_window import CalibrationWindow
from gaime.winusb_keys import is_winusb
from gaime.ui.labels import CHOICES, action_label, input_label, key_choice

STATE_COLOR = {"active": "#2e7d32", "connecting": "#f9a825", "needs_replug": "#c62828",
               "disconnected": "#757575", "released": "#757575"}


class KeyCaptureDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("key.title"))
        self.vk = None
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(t("key.prompt")))
        cancel = QPushButton(t("cancel"))
        cancel.setFocusPolicy(Qt.NoFocus)
        cancel.clicked.connect(self.reject)
        lay.addWidget(cancel)

    def keyPressEvent(self, e):
        vk = e.nativeVirtualKey()
        if vk:
            self.vk = vk
            self.accept()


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


class Lamp(QLabel):
    def __init__(self, text: str):
        super().__init__(text)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumWidth(64)
        self.set_on(False)

    def set_on(self, on: bool) -> None:
        bg = "#43a047" if on else "#424242"
        self.setStyleSheet(f"background:{bg};color:white;border-radius:4px;padding:4px;")


class SettingsWindow(QWidget):
    def __init__(self, engine, save_config: Callable[[], None], autostart_api, autostart_cmd: str,
                 on_language: Callable[[str], None] = lambda code: None,
                 on_hotkey: Callable[[int, int], bool] = lambda mods, vk: True):
        super().__init__()
        self.engine, self.save_config = engine, save_config
        self.autostart, self.autostart_cmd = autostart_api, autostart_cmd
        self.on_language = on_language
        self.on_hotkey = on_hotkey
        self.port: str | None = None
        self.cal_window = None
        self.status_note_key = ""
        self.setWindowTitle(t("settings.title"))
        self.setWindowIcon(app_icon())
        self.resize(560, 640)

        self.tabs = QTabWidget()
        root = QVBoxLayout(self)
        root.addWidget(self.tabs)
        gun_tab = QWidget()
        self.tabs.addTab(gun_tab, t("tab.gun"))
        from gaime.ui.camera_tab import CameraTab
        self.camera_tab = CameraTab()
        self.tabs.addTab(self.camera_tab, t("tab.camera"))
        lay = QVBoxLayout(gun_tab)

        self.status = QLabel()
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

        live = QGroupBox(t("live"))
        g = QGridLayout(live)
        self.raw_label, self.screen_label = QLabel("—"), QLabel("—")
        g.addWidget(QLabel(t("raw_pos")), 0, 0)
        g.addWidget(self.raw_label, 0, 1, 1, 4)
        g.addWidget(QLabel(t("screen_pos")), 1, 0)
        g.addWidget(self.screen_label, 1, 1, 1, 4)
        self.lamps = {name: Lamp(input_label(name)) for name in INPUTS}
        for i, name in enumerate(INPUTS):
            g.addWidget(self.lamps[name], 2, i)
        lay.addWidget(live)

        cal = QGroupBox(t("calibration"))
        c = QVBoxLayout(cal)
        row = QHBoxLayout()
        self.monitor_combo = QComboBox()
        self.monitor_combo.activated.connect(lambda _i: self.monitor_chosen())
        row.addWidget(QLabel(t("game_monitor")))
        row.addWidget(self.monitor_combo, 1)
        self.cal_button = QPushButton(t("calibrate"))
        self.cal_button.clicked.connect(self.start_calibration)
        row.addWidget(self.cal_button)
        c.addLayout(row)
        self.cal_info = QLabel()
        self.cal_info.setWordWrap(True)
        c.addWidget(self.cal_info)
        lay.addWidget(cal)

        mp = QGroupBox(t("mapping"))
        f = QFormLayout(mp)
        self.combos: dict[str, QComboBox] = {}
        for name in INPUTS:
            cb = QComboBox()
            cb.activated.connect(lambda _i, n=name: self.mapping_chosen(n))
            self.combos[name] = cb
            f.addRow(input_label(name) + ":", cb)
        self.hold = QSpinBox(minimum=10, maximum=500, suffix=" ms")
        self.settle = QSpinBox(minimum=0, maximum=500, suffix=" ms")
        self.hold.valueChanged.connect(self.timings_changed)
        self.settle.valueChanged.connect(self.timings_changed)
        f.addRow(t("offscreen_hold"), self.hold)
        f.addRow(t("offscreen_settle"), self.settle)
        self.driver_info = QLabel()
        self.driver_info.setWordWrap(True)
        self.driver_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        f.addRow(self.driver_info)
        lay.addWidget(mp)

        bottom = QHBoxLayout()
        self.autostart_box = QCheckBox(t("autostart"))
        self.autostart_box.setChecked(self.autostart.is_enabled())
        self.autostart_box.toggled.connect(self.autostart_toggled)
        bottom.addWidget(self.autostart_box)
        self.notify_box = QCheckBox(t("notifications_off"))
        self.notify_box.setChecked(not self.engine.config.notifications)
        self.notify_box.toggled.connect(self.notifications_toggled)
        bottom.addWidget(self.notify_box)
        bottom.addStretch(1)
        lay.addLayout(bottom)
        bottom2 = QHBoxLayout()
        bottom2.addWidget(QLabel(t("language")))
        self.lang_combo = QComboBox()
        for code in LANGUAGES:
            self.lang_combo.addItem(LANGUAGE_NAMES[code], code)
        self.lang_combo.setCurrentIndex(LANGUAGES.index(current()))
        self.lang_combo.activated.connect(lambda _i: self.on_language(self.lang_combo.currentData()))
        bottom2.addWidget(self.lang_combo)
        bottom2.addStretch(1)
        self.release_button = QPushButton()
        self.release_button.clicked.connect(self.toggle_release)
        bottom2.addWidget(self.release_button)
        lay.addLayout(bottom2)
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
        about = QPushButton(t("tray.about"))
        about.clicked.connect(self.show_about)
        hk.addWidget(about)
        lay.addLayout(hk)
        self.hint = QLabel()
        self.hint.setStyleSheet("color:#888;")
        lay.addWidget(self.hint)
        self._update_hotkey_texts()
        lay.addStretch(1)

        self._timer = QTimer(self, interval=33, timeout=self.refresh)
        self._timer.start()
        self.refresh()

    # helpers ---------------------------------------------------------------------------
    def profile(self):
        slot = self.engine.config.slot_for_port(self.port) if self.port else None
        return None if slot is None else self.engine.config.slots[slot]

    def _load_profile(self) -> None:
        p = self.profile()
        enabled = p is not None
        for w in (*self.combos.values(), self.hold, self.settle, self.cal_button, self.monitor_combo):
            w.setEnabled(enabled)
        self.monitor_combo.clear()
        self._monitors = list_monitors()
        for m in self._monitors:
            suffix = f"  {t('primary')}" if m.primary else ""
            self.monitor_combo.addItem(f"{m.device}  {m.w}x{m.h}{suffix}", m.device)
        if not p:
            return
        cur, _ = self.engine.monitor_for(self.port)
        idx = self.monitor_combo.findData(cur.device)
        self.monitor_combo.setCurrentIndex(max(idx, 0))
        choices = CHOICES()
        for name, cb in self.combos.items():
            cb.blockSignals(True)
            cb.clear()
            a = p.mapping[name]
            for i, (label, choice) in enumerate(choices):
                cb.addItem(label, i)
                if choice == a:
                    cb.setCurrentIndex(cb.count() - 1)
            if a.kind == "key":
                cb.addItem(action_label(a), "current")
                cb.setCurrentIndex(cb.count() - 1)
            cb.addItem(key_choice(), "capture")
            cb.blockSignals(False)
        for spin, val in ((self.hold, p.offscreen_hold_ms), (self.settle, p.offscreen_settle_ms)):
            spin.blockSignals(True)
            spin.setValue(val)
            spin.blockSignals(False)

    def _changed(self) -> None:
        self.engine.profile_changed(self.port)
        self.save_config()

    # slots ------------------------------------------------------------------------------
    def mapping_chosen(self, name: str) -> None:
        p, data = self.profile(), self.combos[name].currentData()
        if data == "capture":
            dlg = KeyCaptureDialog(self)
            if dlg.exec() and dlg.vk:
                p.mapping[name] = Action("key", f"0x{dlg.vk:02X}")
        elif isinstance(data, int):
            p.mapping[name] = CHOICES()[data][1]
        self._changed()
        self._load_profile()

    def monitor_chosen(self) -> None:
        """Game monitor changed: move the gun there now, carrying the calibration over as screen fractions."""
        p = self.profile()
        new = next((m for m in self._monitors if m.device == self.monitor_combo.currentData()), None)
        if p is None or new is None:
            return
        old = p.monitor or self.engine.monitor_for(self.port)[0]
        if new == old:
            return
        if p.calibration:
            p.calibration = retarget_homography(p.calibration, (old.x, old.y, old.w, old.h),
                                                (new.x, new.y, new.w, new.h))
            self.status_note_key = "note.recalibrate_size" if (old.w, old.h) != (new.w, new.h) else ""
        p.monitor = new
        self._changed()

    def timings_changed(self) -> None:
        p = self.profile()
        if p:
            p.offscreen_hold_ms, p.offscreen_settle_ms = self.hold.value(), self.settle.value()
            self._changed()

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

    def start_calibration(self) -> None:
        if self.cal_window is not None or not self.port:
            return
        dev = self.monitor_combo.currentData()
        mon = next((m for m in self._monitors if m.device == dev), self._monitors[0])
        port = self.port

        def done(h):
            self.cal_window = None
            if h is not None:
                p = self.engine.config.slots[self.engine.config.slot_for_port(port)]
                p.calibration, p.monitor = h, mon
                self._changed()

        self.cal_window = CalibrationWindow(self.engine, port, mon, done)

    def shutdown(self) -> None:
        self._timer.stop()
        self.camera_tab.stop()

    def refresh(self) -> None:
        port = self.engine.active_port()
        if port is None:
            port = self.engine.config.slots[0].port_id
        if port != self.port:
            self.port = port
            self._load_profile()
        self.release_button.setText(t("take") if self.engine.released else t("release"))
        if not self.port:
            self.status.setText(t("no_gun"))
            return
        state = self.engine.status().get(self.port, "disconnected")
        text = t(f"state.{state}") if f"state.{state}" in _STATE_KEYS else state
        color = STATE_COLOR.get(state, "#757575")
        extra = f"<br><span style='color:#c62828'>HidHide: {self.engine.hidhide_error}</span>" if self.engine.hidhide_error else ""
        note = f"<br><span style='color:#888'>{t(self.status_note_key)}</span>" if self.status_note_key else ""
        if self.engine.paused:
            note += f"<br><span style='color:#f9a825'>{t('paused_user', hotkey=self.hotkey_label.text())}</span>"
        self.status.setText(f"<b>{self.profile().name}</b> — port {self.port}<br>"
                            f"{t('state')} <span style='color:{color}'><b>{text}</b></span>{extra}{note}")
        raw = self.engine.last_raw(self.port)
        self.raw_label.setText(f"x={raw.x}  y={raw.y}" if raw else "—")
        scr = self.engine.last_screen(self.port)
        self.screen_label.setText(f"x={scr[0]:.0f}  y={scr[1]:.0f}" if scr else "—")
        btn = self.engine.buttons(self.port)
        for name, lamp in self.lamps.items():
            lamp.set_on(btn.get(name, False))
        drv = self.engine.key_driver(self.port)
        if is_winusb(drv):
            self.driver_info.setText(t("drv.winusb"))
            self.driver_info.setStyleSheet("color:#2e7d32;")
        else:
            self.driver_info.setText(t("drv.other", name=drv or t("drv.unknown")))
            self.driver_info.setStyleSheet("color:#888;")
        p = self.profile()
        if p.calibration is None:
            self.cal_info.setText(t("cal.none"))
        elif self.engine.calibration_stale(self.port):
            self.cal_info.setText(f"<span style='color:#c62828'>{t('cal.stale')}</span>")
        else:
            self.cal_info.setText(t("cal.ok", device=p.monitor.device, w=p.monitor.w, h=p.monitor.h))


_STATE_KEYS = {f"state.{s}" for s in STATE_COLOR}
