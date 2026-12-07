"""One settings tab per gun slot: gun selector, output, live view, calibration, mapping."""
from dataclasses import replace
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QDoubleSpinBox, QFormLayout, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSpacerItem, QSpinBox, QVBoxLayout,
                               QWidget)

from gaime.pad_gesture import (THRESHOLD_DEFAULT, THRESHOLD_MAX, THRESHOLD_MIN, WINDOW_DEFAULT_MS, WINDOW_MAX_MS,
                               WINDOW_MIN_MS)
from gaime.pad_velocity import DEADZONE_DEFAULT, DEADZONE_MAX, SCALE_DEFAULT, SCALE_MAX, SCALE_MIN
from gaime.config import (RELATIVE_SCALE_DEFAULT, OFFSCREEN_HOLD_DEFAULT, OFFSCREEN_SETTLE_DEFAULT, TURBO_HZ_DEFAULT, RELATIVE_SCALE_MAX, RELATIVE_SCALE_MIN, SLOT_COUNT, TURBO_HZ_MAX, TURBO_HZ_MIN,
                          TURBO_KINDS, Action, apply_game_monitor, is_vjoy, is_x360, store_calibration,
                          vjoy_device, x360_pad)
from gaime.smoothing import STRENGTH_DEFAULT
from gaime.devices import run_elevated, serial_ignore_command, serial_ignored
from gaime import profile_file
from gaime.output_vigem import vigem_available
from gaime.output_vjoy import GESTURE_BUTTONS, existing_devices
from gaime.constants import INPUTS
from gaime.i18n import STRINGS, t
from gaime.ui.calibration_window import CalibrationWindow
from gaime.ui.widgets import ElidedLabel
from gaime.ui.labels import CHOICES, action_label, input_label, key_choice, port_label
from gaime.winusb_keys import is_winusb

MESSAGE_S = 4  # "profile saved / loaded" stays this long
WARNING_S = 10  # errors and "loaded, but ..." warnings stay longer
STATE_COLOR = {"active": "#2e7d32", "connecting": "#f9a825", "needs_replug": "#c62828",
               "disconnected": "#757575", "released": "#757575", "unassigned": "#757575"}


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


class Lamp(QLabel):
    def __init__(self, text: str):
        super().__init__(text)
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumWidth(64)
        self.set_on(False)

    def set_on(self, on: bool) -> None:
        bg = "#43a047" if on else "#424242"
        self.setStyleSheet(f"background:{bg};color:white;border-radius:4px;padding:4px;")


class GunTab(QWidget):
    def __init__(self, engine, slot: int, save_config: Callable[[], None], note: Callable[[], str] = lambda: "",
                 on_mapping_toggled: Callable[[bool], None] | None = None):
        super().__init__()
        self.engine, self.slot, self.save_config, self._note = engine, slot, save_config, note
        self.on_mapping_toggled = on_mapping_toggled  # settings window: fold / unfold the panel in every tab
        self.cal_window = None
        self.status_note_key = ""
        self._loaded_for: object = object()  # forces the first _load_profile
        self._loaded_output: str | None = None  # output the tab was last loaded for
        self._ports_shown: tuple = ()
        columns = QHBoxLayout(self)  # left: gun, state, live view, calibration — right: button mapping (folds away)
        lay = QVBoxLayout()
        columns.addLayout(lay, 1)
        self.mapping_panel = QWidget()
        right = QVBoxLayout(self.mapping_panel)
        right.setContentsMargins(0, 0, 0, 0)
        columns.addWidget(self.mapping_panel, 1)
        # aiming options of the output (relative mouse, stick, velocity, gestures, smoothing): own window
        self.advanced = QDialog(self)
        self.advanced.setWindowTitle(t("advanced.title", n=slot + 1))
        adv_lay = QVBoxLayout(self.advanced)
        adv = QFormLayout()
        adv_lay.addLayout(adv)
        adv_close = QPushButton(t("close"))
        adv_close.clicked.connect(self.advanced.accept)
        adv_lay.addWidget(adv_close, 0, Qt.AlignRight)

        top = QFormLayout()
        self.port_combo = QComboBox()
        self.port_combo.activated.connect(lambda _i: self.port_chosen())
        top.addRow(t("gun.select"), self.port_combo)
        self.output_combo = QComboBox()
        self.output_combo.activated.connect(lambda _i: self.output_chosen())
        top.addRow(t("gun.output"), self.output_combo)
        self.output_status = QLabel()
        self.output_status.setWordWrap(True)
        top.addRow("", self.output_status)
        adv_row = QHBoxLayout()
        self.advanced_button = QPushButton(t("advanced"))
        self.advanced_button.setToolTip(t("advanced.tip"))
        self.advanced_button.clicked.connect(self.show_advanced)
        adv_row.addWidget(self.advanced_button)
        self.advanced_summary = ElidedLabel()  # what is on, e.g. "gesty · wygładzanie 5"; one line, never wraps
        self.advanced_summary.setStyleSheet("color:#888;")
        adv_row.addWidget(self.advanced_summary, 1)
        # fold / unfold the button mapping panel, which comes out on the right of this column
        self.mapping_toggle = QPushButton()
        self.mapping_toggle.setCheckable(True)
        self.mapping_toggle.toggled.connect(self.mapping_toggled)
        adv_row.addWidget(self.mapping_toggle)
        top.addRow("", adv_row)
        self.mapping_unsaved = QLabel(t("mapping.unsaved"))  # red, under the mapping button, while edits are unsaved
        self.mapping_unsaved.setStyleSheet("color:#c62828;")
        self.mapping_unsaved.setVisible(False)
        top.addRow("", self.mapping_unsaved)
        top.setAlignment(self.mapping_unsaved, Qt.AlignRight)
        self.relative_row = QWidget()  # cursor output only: relative moves for DirectInput games
        rel = QHBoxLayout(self.relative_row)
        rel.setContentsMargins(0, 0, 0, 0)
        self.relative_box = QCheckBox(t("cursor.relative"))
        self.relative_box.toggled.connect(lambda _on: self.relative_changed())
        rel.addWidget(self.relative_box)
        rel.addWidget(QLabel(t("cursor.scale")))
        self.relative_scale = QDoubleSpinBox(minimum=RELATIVE_SCALE_MIN, maximum=RELATIVE_SCALE_MAX, singleStep=0.1,
                                             decimals=1)
        self.relative_scale.valueChanged.connect(lambda _v: self.relative_changed())
        rel.addWidget(self.relative_scale)
        self.relative_reset = self._reset_button(self.relative_scale, RELATIVE_SCALE_DEFAULT)
        rel.addWidget(self.relative_reset)
        rel.addStretch(1)
        adv.addRow(self.relative_row)  # full width: no empty label column in front
        self.stick_row = QWidget()  # Xbox pad output only: which stick aims
        st = QHBoxLayout(self.stick_row)
        st.setContentsMargins(0, 0, 0, 0)
        st.addWidget(QLabel(t("pad.stick")))
        self.stick_combo = QComboBox()
        for side in ("right", "left"):
            self.stick_combo.addItem(t(f"pad.stick.{side}"), side)
        self.stick_combo.setToolTip(t("pad.stick.tip"))
        self.stick_combo.currentIndexChanged.connect(lambda _i: self.stick_chosen())
        st.addWidget(self.stick_combo)
        st.addStretch(1)
        adv.addRow(self.stick_row)
        self.velocity_row = QWidget()  # Xbox pad output only: the stick follows the aim's speed
        vr = QVBoxLayout(self.velocity_row)
        vr.setContentsMargins(0, 0, 0, 0)
        self.velocity_box = QCheckBox(t("pad.velocity"))
        self.velocity_box.setToolTip(t("pad.velocity.tip"))
        self.velocity_box.toggled.connect(lambda _on: self.velocity_changed())
        vr.addWidget(self.velocity_box)
        vs = QHBoxLayout()
        vs.addWidget(QLabel(t("pad.velocity.scale")))
        self.velocity_scale = QDoubleSpinBox(minimum=SCALE_MIN, maximum=SCALE_MAX, singleStep=0.1, decimals=1)
        self.velocity_scale.valueChanged.connect(lambda _v: self.velocity_changed())
        vs.addWidget(self.velocity_scale)
        self.velocity_scale_reset = self._reset_button(self.velocity_scale, SCALE_DEFAULT)
        vs.addWidget(self.velocity_scale_reset)
        deadzone_label = QLabel(t("pad.deadzone"))
        deadzone_label.setToolTip(t("pad.deadzone.tip"))
        vs.addWidget(deadzone_label)
        self.deadzone = QSpinBox(minimum=0, maximum=DEADZONE_MAX, suffix=" %")
        self.deadzone.setToolTip(t("pad.deadzone.tip"))
        self.deadzone.valueChanged.connect(lambda _v: self.velocity_changed())
        vs.addWidget(self.deadzone)
        self.deadzone_reset = self._reset_button(self.deadzone, DEADZONE_DEFAULT)
        vs.addWidget(self.deadzone_reset)
        vs.addStretch(1)
        vr.addLayout(vs)
        adv.addRow(self.velocity_row)
        self.gestures_row = QWidget()  # Xbox pad output only: fast sweeps flick the other stick
        gr = QVBoxLayout(self.gestures_row)
        gr.setContentsMargins(0, 0, 0, 0)
        self.gestures_box = QCheckBox(t("pad.gestures"))
        self.gestures_box.setToolTip(t("pad.gestures.tip"))
        self.gestures_box.toggled.connect(lambda _on: self.gestures_changed())
        gr.addWidget(self.gestures_box)
        gs = QHBoxLayout()
        threshold_label = QLabel(t("pad.gestures.threshold"))
        threshold_label.setToolTip(t("pad.gestures.threshold.tip"))
        gs.addWidget(threshold_label)
        self.gesture_threshold = QSpinBox(minimum=THRESHOLD_MIN, maximum=THRESHOLD_MAX, suffix=" %")
        self.gesture_threshold.setToolTip(t("pad.gestures.threshold.tip"))
        self.gesture_threshold.valueChanged.connect(lambda _v: self.gestures_changed())
        gs.addWidget(self.gesture_threshold)
        self.gesture_threshold_reset = self._reset_button(self.gesture_threshold, THRESHOLD_DEFAULT)
        gs.addWidget(self.gesture_threshold_reset)
        window_label = QLabel(t("pad.gestures.window"))
        window_label.setToolTip(t("pad.gestures.window.tip"))
        gs.addWidget(window_label)
        self.gesture_window = QSpinBox(minimum=WINDOW_MIN_MS, maximum=WINDOW_MAX_MS, singleStep=50, suffix=" ms")
        self.gesture_window.setToolTip(t("pad.gestures.window.tip"))
        self.gesture_window.valueChanged.connect(lambda _v: self.gestures_changed())
        gs.addWidget(self.gesture_window)
        self.gesture_window_reset = self._reset_button(self.gesture_window, WINDOW_DEFAULT_MS)
        gs.addWidget(self.gesture_window_reset)
        self.gesture_target_label = QLabel(t("pad.gestures.target"))  # Xbox pad and vJoy
        gt = QHBoxLayout()  # own line: the threshold row is already long
        gt.addWidget(self.gesture_target_label)
        self.gesture_target = QComboBox()  # items filled per output kind in _sync_gestures
        self._gesture_target_kind = None
        self.gesture_target.currentIndexChanged.connect(lambda _i: self.gesture_target_chosen())
        gt.addWidget(self.gesture_target)
        gt.addStretch(1)
        gs.addStretch(1)
        gr.addLayout(gs)
        gr.addLayout(gt)
        self.gesture_buttons_warning = QLabel(t("vjoy.gestures.buttons_missing"))  # vJoy device without buttons 6-9
        self.gesture_buttons_warning.setWordWrap(True)
        self.gesture_buttons_warning.setStyleSheet("color:#c62828;")
        self.gesture_buttons_warning.setVisible(False)
        gr.addWidget(self.gesture_buttons_warning)
        adv.addRow(self.gestures_row)
        smoothing_row = QWidget()  # any output; applies at once, per gun tab
        sm = QHBoxLayout(smoothing_row)
        sm.setContentsMargins(0, 0, 0, 0)
        self.smoothing_box = QCheckBox(t("smoothing"))
        self.smoothing_box.setToolTip(t("smoothing.tip"))
        self.smoothing_box.toggled.connect(lambda _on: self.smoothing_changed())
        sm.addWidget(self.smoothing_box)
        sm.addWidget(QLabel(t("smoothing.strength")))
        self.smoothing_strength = QSpinBox(minimum=1, maximum=10)
        self.smoothing_strength.valueChanged.connect(lambda _v: self.smoothing_changed())
        sm.addWidget(self.smoothing_strength)
        self.smoothing_reset = self._reset_button(self.smoothing_strength, STRENGTH_DEFAULT)
        sm.addWidget(self.smoothing_reset)
        sm.addStretch(1)
        adv.addRow(smoothing_row)
        lay.addLayout(top)

        self.status = QLabel()
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.serial_fix_button = QPushButton(t("serial.fix"))
        self.serial_fix_button.clicked.connect(self.fix_serial)
        self.serial_fix_button.setVisible(False)
        lay.addWidget(self.serial_fix_button)

        live = self.live_group = QGroupBox(t("live"))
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
        row = QHBoxLayout(cal)  # one line: calibration status on the left, the button on the right
        self.cal_info = QLabel()
        self.cal_info.setWordWrap(True)
        row.addWidget(self.cal_info, 1)
        self.cal_button = QPushButton(t("calibrate"))
        self.cal_button.clicked.connect(self.start_calibration)
        row.addWidget(self.cal_button, 0, Qt.AlignVCenter)
        self.cal_test_button = QPushButton(t("cal.check"))  # only for a calibration made on the game monitor
        self.cal_test_button.setToolTip(t("cal.check.tip"))
        self.cal_test_button.clicked.connect(self.start_calibration_test)
        row.addWidget(self.cal_test_button, 0, Qt.AlignVCenter)
        lay.addWidget(cal)

        prof = QGroupBox(t("profile"))  # the whole tab configuration to / from a file (e.g. one file per game)
        pv = QVBoxLayout(prof)
        prow = QHBoxLayout()
        self.profile_save_button = QPushButton(t("profile.save"))
        self.profile_save_button.setToolTip(t("profile.save.tip"))
        self.profile_save_button.clicked.connect(lambda _c=False: self.save_profile_file())
        prow.addWidget(self.profile_save_button)
        self.profile_load_button = QPushButton(t("profile.load"))
        self.profile_load_button.setToolTip(t("profile.load.tip"))
        self.profile_load_button.clicked.connect(lambda _c=False: self.load_profile_file())
        prow.addWidget(self.profile_load_button)
        prow.addStretch(1)
        pv.addLayout(prow)
        self.profile_note = QLabel()
        self.profile_note.setWordWrap(True)
        self.profile_note.setVisible(False)
        pv.addWidget(self.profile_note)
        lay.addWidget(prof)

        mp = self.mapping_group = QGroupBox(t("mapping"))
        f = QFormLayout(mp)
        self.combos: dict[str, QComboBox] = {}
        self.turbo_boxes: dict[str, QCheckBox] = {}
        for name in INPUTS:
            cb = QComboBox()
            cb.activated.connect(lambda _i, n=name: self.mapping_chosen(n))
            self.combos[name] = cb
            turbo = QCheckBox(t("turbo"))  # repeat while held (mouse / key / joystick button only)
            turbo.toggled.connect(lambda _on, n=name: self.turbo_toggled(n))
            self.turbo_boxes[name] = turbo
            row = QHBoxLayout()
            row.addWidget(cb, 1)
            row.addWidget(turbo)
            f.addRow(input_label(name) + ":", row)
        self.hold = QSpinBox(minimum=10, maximum=500, suffix=" ms")
        self.settle = QSpinBox(minimum=0, maximum=500, suffix=" ms")
        self.turbo_hz = QSpinBox(minimum=TURBO_HZ_MIN, maximum=TURBO_HZ_MAX, suffix=" Hz")
        self.hold.valueChanged.connect(self.timings_changed)
        self.settle.valueChanged.connect(self.timings_changed)
        self.turbo_hz.valueChanged.connect(self.timings_changed)
        self.reset_buttons: dict[str, QPushButton] = {}
        self.timing_headers: dict[str, QLabel] = {}
        for key, spin, default in (("turbo_hz", self.turbo_hz, TURBO_HZ_DEFAULT),
                                   ("offscreen_hold", self.hold, OFFSCREEN_HOLD_DEFAULT),
                                   ("offscreen_settle", self.settle, OFFSCREEN_SETTLE_DEFAULT)):
            if key == "turbo_hz":  # a blank line between the buttons and the timings
                f.addItem(QSpacerItem(0, self.fontMetrics().height(), QSizePolicy.Minimum, QSizePolicy.Fixed))
            section = {"offscreen_hold": "offscreen.section"}.get(key)
            if section is not None:  # grey heading, short labels under it: keeps the mapping column narrow
                header = QLabel(t(section))
                header.setStyleSheet("color:#888;")
                self.timing_headers[section] = header
                f.addRow(header)
            reset = self._reset_button(spin, default)  # a draft edit, like typing
            self.reset_buttons[key] = reset
            row = QHBoxLayout()
            row.addWidget(spin, 1)
            row.addWidget(reset)
            f.addRow(t(key), row)
        buttons = QHBoxLayout()
        self.mapping_save_file_button = QPushButton(t("mapping.file_save"))
        self.mapping_save_file_button.setToolTip(t("mapping.file_save.tip"))
        self.mapping_save_file_button.clicked.connect(lambda _c=False: self.save_mapping_file())
        buttons.addWidget(self.mapping_save_file_button)
        self.mapping_load_file_button = QPushButton(t("mapping.file_load"))
        self.mapping_load_file_button.setToolTip(t("mapping.file_load.tip"))
        self.mapping_load_file_button.clicked.connect(lambda _c=False: self.load_mapping_file())
        buttons.addWidget(self.mapping_load_file_button)
        buttons.addStretch(1)
        self.cancel_button = QPushButton(t("mapping.cancel"))
        self.cancel_button.clicked.connect(self.cancel_mapping)
        buttons.addWidget(self.cancel_button)
        self.save_button = QPushButton(t("mapping.save"))
        self.save_button.clicked.connect(self.save_mapping)
        buttons.addWidget(self.save_button)
        f.addRow(buttons)
        self.mapping_note = QLabel()
        self.mapping_note.setWordWrap(True)
        self.mapping_note.setVisible(False)
        f.addRow(self.mapping_note)
        self.driver_info = QLabel()
        self.driver_info.setWordWrap(True)
        self.driver_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        f.addRow(self.driver_info)
        right.addWidget(mp)
        right.addStretch(1)
        self._draft: dict | None = None  # unsaved mapping edits (mapping / hold / settle / turbo)
        lay.addStretch(1)
        self.set_mapping_shown(self.engine.config.mapping_shown)
        self.refresh()

    # folding ---------------------------------------------------------------------------
    def show_advanced(self) -> None:
        self.advanced.open()

    def set_mapping_shown(self, on: bool) -> None:
        """Show / hide the mapping panel without saving the choice (the settings window syncs all tabs)."""
        self.mapping_panel.setVisible(on)
        self.mapping_toggle.blockSignals(True)
        self.mapping_toggle.setChecked(on)
        self.mapping_toggle.blockSignals(False)
        self._update_mapping_toggle_text()

    def _update_mapping_toggle_text(self) -> None:
        on = self.mapping_toggle.isChecked()
        text = t("mapping.hide" if on else "mapping.show")
        dirty = self._draft_dirty()
        if self.mapping_unsaved.isVisibleTo(self) != dirty:
            self.mapping_unsaved.setVisible(dirty)
        if self.mapping_toggle.text() != text:
            self.mapping_toggle.setText(text)

    def _draft_dirty(self) -> bool:
        return getattr(self, "_draft", None) is not None and getattr(self, "save_button", None) is not None \
            and self.save_button.isEnabled()

    def mapping_toggled(self, on: bool) -> None:
        self.engine.config.mapping_shown = on
        self.save_config()
        if self.on_mapping_toggled is not None:
            self.on_mapping_toggled(on)
        else:
            self.set_mapping_shown(on)

    def _advanced_summary_text(self) -> str:
        p = self.profile
        parts = []
        if p.output == "cursor" and self.engine.config.cursor_relative:
            parts.append(t("summary.relative"))
        if is_x360(p.output):
            parts.append(t("summary.stick", side=t(f"pad.stick.{p.pad_stick}")))
            if p.pad_velocity:
                parts.append(t("summary.velocity"))
        if p.pad_gestures:
            parts.append(t("summary.gestures"))
        if p.smoothing:
            parts.append(t("summary.smoothing", n=p.smoothing_strength))
        return " · ".join(parts) or t("summary.none")

    # helpers ---------------------------------------------------------------------------
    @property
    def profile(self):
        return self.engine.config.slots[self.slot]

    @property
    def port(self) -> str | None:
        return self.profile.port_id

    def _changed(self) -> None:
        self.engine.profile_changed(self.slot)
        self.save_config()

    def _refresh_ports(self) -> None:
        ports = self.engine.known_ports()
        status = self.engine.status()
        shown = (tuple(ports), tuple(status.get(p) for p in ports), self.port)
        if shown == self._ports_shown:
            return
        self._ports_shown = shown
        self.port_combo.blockSignals(True)
        self.port_combo.clear()
        self.port_combo.addItem(t("gun.none"), None)
        for p in ports:
            self.port_combo.addItem(port_label(p, status.get(p, "disconnected")), p)
        self.port_combo.setCurrentIndex(max(self.port_combo.findData(self.port), 0))
        self.port_combo.blockSignals(False)

    def _mapping_state(self) -> dict:
        """The mapping shown in the tab: the unsaved draft if there is one, else the saved profile."""
        if self._draft is not None:
            return self._draft
        return self._saved_state()

    def _saved_state(self) -> dict:
        p = self.profile
        return {"mapping": dict(p.mapping), "hold": p.offscreen_hold_ms, "settle": p.offscreen_settle_ms,
                "turbo": [n for n in INPUTS if n in p.turbo and p.mapping[n].kind in TURBO_KINDS],
                "turbo_hz": p.turbo_hz}

    def _set_draft(self, draft: dict) -> None:
        saved = self._saved_state()
        self._draft = None if draft == saved else draft
        dirty = self._draft is not None
        self.save_button.setEnabled(dirty)
        self.cancel_button.setEnabled(dirty)

    def save_mapping(self) -> None:
        if self._draft is None:
            return
        p = self.profile
        p.mapping = dict(self._draft["mapping"])
        p.offscreen_hold_ms, p.offscreen_settle_ms = self._draft["hold"], self._draft["settle"]
        p.turbo, p.turbo_hz = list(self._draft["turbo"]), self._draft["turbo_hz"]
        self._set_draft(self._mapping_state())
        self._changed()

    # profile files ------------------------------------------------------------------------
    @staticmethod
    def _message(label: QLabel, text: str, error: bool = False) -> None:
        """Show a file message for a few seconds (warnings and errors longer)."""
        label.setStyleSheet("color:#c33;" if error else "color:#888;")
        label.setText(text)
        label.setVisible(bool(text))
        timer = label.property("hide_timer")
        if timer is None:
            timer = QTimer(label, singleShot=True)
            timer.timeout.connect(lambda: label.setVisible(False))
            label.setProperty("hide_timer", timer)
        timer.start(round((WARNING_S if error else MESSAGE_S) * 1000))

    def _profile_message(self, text: str, error: bool = False) -> None:
        self._message(self.profile_note, text, error)

    def _shown_profile(self):
        """The tab's profile as shown: unsaved mapping edits included."""
        st = self._mapping_state()
        return replace(self.profile, mapping=dict(st["mapping"]), offscreen_hold_ms=st["hold"],
                       offscreen_settle_ms=st["settle"], turbo=list(st["turbo"]), turbo_hz=st["turbo_hz"])

    def _ask_save_path(self, title: str) -> Path | None:
        path, _ = QFileDialog.getSaveFileName(self, title, self._profile_dialog_dir(), t("profile.filter"))
        if not path:
            return None
        return Path(path) if Path(path).suffix.lower() == ".json" else Path(path + ".json")

    def _ask_load(self, title: str, label: QLabel):
        """(path, loaded file) or None (cancelled, or an error shown in `label`)."""
        path, _ = QFileDialog.getOpenFileName(self, title, self._profile_dialog_dir(), t("profile.filter"))
        if not path:
            return None
        try:
            return Path(path), profile_file.read(Path(path))
        except profile_file.ProfileFileError as e:
            msg = t("profile.not_profile") if "not a GAIME" in str(e) else str(e)
            self._message(label, t("profile.error", error=msg), error=True)
            return None

    def save_mapping_file(self) -> None:
        """Save only the mapping panel (as shown, unsaved edits included)."""
        path = self._ask_save_path(t("mapping.file_save"))
        if path is None:
            return
        try:
            profile_file.write(path, profile_file.export_mapping(self._shown_profile()))
        except OSError as e:
            self._message(self.mapping_note, t("profile.error", error=e), error=True)
            return
        self._message(self.mapping_note, t("profile.saved", name=path.stem))

    def load_mapping_file(self) -> None:
        """Load the mapping (from a mapping or a profile file) as unsaved edits: Save applies it, Cancel undoes it."""
        got = self._ask_load(t("mapping.file_load"), self.mapping_note)
        if got is None:
            return
        path, loaded = got
        fields, dropped = profile_file.resolve(loaded, self.profile.output, self.slot, profile_file.MAPPING_FIELDS)
        if not fields:
            self._message(self.mapping_note, t("mapping.file_none"), error=True)
            return
        st = dict(self._mapping_state())
        mapping = fields.get("mapping", st["mapping"])
        st.update(mapping=dict(mapping), hold=fields.get("offscreen_hold_ms", st["hold"]),
                  settle=fields.get("offscreen_settle_ms", st["settle"]), turbo_hz=fields.get("turbo_hz", st["turbo_hz"]))
        turbo = fields.get("turbo", st["turbo"])
        st["turbo"] = [n for n in INPUTS if n in turbo and mapping[n].kind in TURBO_KINDS]
        self._set_draft(st)
        self._load_profile()
        lines = [t("mapping.file_loaded", name=path.stem)]
        if dropped:
            lines.append(t("profile.dropped", n=dropped))
        self._message(self.mapping_note, " ".join(lines), error=bool(dropped))

    def _profile_dialog_dir(self) -> str:
        d = profile_file.default_dir()
        try:
            d.mkdir(parents=True, exist_ok=True)
        except OSError:
            return str(Path.home())
        return str(d)

    def save_profile_file(self) -> None:
        """Save what the tab shows (unsaved mapping edits included) to a file."""
        path = self._ask_save_path(t("profile.save"))
        if path is None:
            return
        try:
            profile_file.write(path, profile_file.export(self._shown_profile(), self.engine.config))
        except OSError as e:
            self._profile_message(t("profile.error", error=e), error=True)
            return
        self._profile_message(t("profile.saved", name=path.stem))

    def load_profile_file(self) -> None:
        """Load a profile file into this tab and apply it at once (unsaved mapping edits are dropped)."""
        got = self._ask_load(t("profile.load"), self.profile_note)
        if got is None:
            return
        path, loaded = got
        self._draft = None
        result = self.engine.apply_profile_file(self.slot, loaded, vigem_available())
        self.save_config()
        self._load_profile()
        lines = [t("profile.loaded", name=path.stem)]
        if result["pad_missing"]:
            lines.append(t("profile.pad_missing"))
        if result["dropped"]:
            lines.append(t("profile.dropped", n=result["dropped"]))
        self._profile_message(" ".join(lines), error=len(lines) > 1)

    def cancel_mapping(self) -> None:
        self._draft = None
        self._set_draft(self._mapping_state())
        self._load_profile()

    def _fill_outputs(self) -> None:
        per_tab = set(range(1, SLOT_COUNT + 1))  # always offer one device per tab; a disabled one shows "missing"
        devices = sorted(per_tab | set(existing_devices()) | ({vjoy_device(self.profile.output)} - {None}))
        self.output_combo.blockSignals(True)
        self.output_combo.clear()
        self.output_combo.addItem(t("gun.output.cursor"), "cursor")
        for n in devices:
            self.output_combo.addItem(t("gun.output.vjoy_n", n=n), f"vjoy:{n}")
        pads = (per_tab if vigem_available() else set()) | ({x360_pad(self.profile.output)} - {None})
        for n in sorted(pads):  # Xbox pads only with ViGEmBus; the one in use always stays listed
            self.output_combo.addItem(t("gun.output.x360_n", n=n), f"x360:{n}")
        self.output_combo.setCurrentIndex(max(self.output_combo.findData(self.profile.output), 0))
        self.output_combo.blockSignals(False)

    def output_chosen(self) -> None:
        """Immediate: swaps with the other tab if it had this output; unsaved mapping edits are dropped."""
        spec = self.output_combo.currentData()
        if spec is None or spec == self.profile.output:
            return
        self._draft = None
        self.engine.set_output(self.slot, spec)
        self.save_config()
        self._load_profile()

    @staticmethod
    def _reset_button(spin, default) -> QPushButton:
        """'Przywróć' next to a field: sets the default; the tooltip names it."""
        reset = QPushButton(t("reset"))
        reset.setToolTip(t("reset.tip", value=f"{spin.textFromValue(default)}{spin.suffix()}"))
        reset.setFocusPolicy(Qt.NoFocus)  # it disables itself on click; focus must not jump to the next field
        reset.clicked.connect(lambda _c=False: spin.setValue(default))
        return reset

    def relative_changed(self) -> None:
        on = self.relative_box.isChecked()
        self.relative_scale.setEnabled(on)
        self.relative_reset.setEnabled(on and round(self.relative_scale.value(), 1) != RELATIVE_SCALE_DEFAULT)
        self.engine.set_cursor_mode(on, round(self.relative_scale.value(), 1))
        self.save_config()

    def _sync_relative(self) -> None:
        cfg = self.engine.config
        self.relative_row.setVisible(self.profile.output == "cursor")
        for widget, value in ((self.relative_box, cfg.cursor_relative), (self.relative_scale, cfg.relative_scale)):
            widget.blockSignals(True)
            (widget.setChecked if widget is self.relative_box else widget.setValue)(value)
            widget.blockSignals(False)
        self.relative_scale.setEnabled(cfg.cursor_relative)
        self.relative_reset.setEnabled(cfg.cursor_relative and cfg.relative_scale != RELATIVE_SCALE_DEFAULT)

    def stick_chosen(self) -> None:
        side = self.stick_combo.currentData()
        if side and side != self.profile.pad_stick:
            self.engine.set_pad_stick(self.slot, side)
            self.save_config()

    def _sync_stick(self) -> None:
        self.stick_row.setVisible(is_x360(self.profile.output))
        self.stick_combo.blockSignals(True)
        self.stick_combo.setCurrentIndex(max(self.stick_combo.findData(self.profile.pad_stick), 0))
        self.stick_combo.blockSignals(False)

    def _velocity_values(self) -> tuple[bool, float, int]:
        return self.velocity_box.isChecked(), round(self.velocity_scale.value(), 1), self.deadzone.value()

    def _enable_velocity_fields(self, on: bool, scale: float, deadzone: int) -> None:
        for widget in (self.velocity_scale, self.deadzone):
            widget.setEnabled(on)
        self.velocity_scale_reset.setEnabled(on and scale != SCALE_DEFAULT)
        self.deadzone_reset.setEnabled(on and deadzone != DEADZONE_DEFAULT)

    def velocity_changed(self) -> None:
        on, scale, deadzone = self._velocity_values()
        self._enable_velocity_fields(on, scale, deadzone)
        self.engine.set_pad_velocity(self.slot, on, scale, deadzone)
        self.save_config()

    def _sync_velocity(self) -> None:
        p = self.profile
        self.velocity_row.setVisible(is_x360(p.output))
        widgets = (self.velocity_box, self.velocity_scale, self.deadzone)
        for widget in widgets:
            widget.blockSignals(True)
        self.velocity_box.setChecked(p.pad_velocity)
        self.velocity_scale.setValue(p.pad_velocity_scale)
        self.deadzone.setValue(p.pad_deadzone)
        for widget in widgets:
            widget.blockSignals(False)
        self._enable_velocity_fields(p.pad_velocity, p.pad_velocity_scale, p.pad_deadzone)

    def _current_gesture_target(self) -> str:
        p = self.profile
        return p.vjoy_gesture_target if is_vjoy(p.output) else p.pad_gesture_target

    def gesture_target_chosen(self) -> None:
        target = self.gesture_target.currentData()
        if target and target != self._current_gesture_target():
            self.engine.set_pad_gesture_target(self.slot, target)
            self.save_config()
        self._update_gesture_warning()

    def _update_gesture_warning(self) -> None:
        """Red warning while vJoy gestures go to joystick buttons the device does not have (6-9)."""
        p = self.profile
        show = False
        if is_vjoy(p.output) and p.pad_gestures and p.vjoy_gesture_target == "buttons":
            buttons = getattr(self.engine.output(self.slot), "buttons", None)
            show = isinstance(buttons, int) and buttons < max(GESTURE_BUTTONS.values())
        if self.gesture_buttons_warning.isHidden() == show:
            self.gesture_buttons_warning.setVisible(show)

    def _enable_gesture_fields(self, on: bool, pct: int, window_ms: int) -> None:
        self.gesture_target.setEnabled(on)
        self.gesture_threshold.setEnabled(on)
        self.gesture_threshold_reset.setEnabled(on and pct != THRESHOLD_DEFAULT)
        self.gesture_window.setEnabled(on)
        self.gesture_window_reset.setEnabled(on and window_ms != WINDOW_DEFAULT_MS)

    def gestures_changed(self) -> None:
        on, pct, window_ms = self.gestures_box.isChecked(), self.gesture_threshold.value(), self.gesture_window.value()
        self._enable_gesture_fields(on, pct, window_ms)
        self.engine.set_pad_gestures(self.slot, on, pct, window_ms)
        self.save_config()
        self._update_gesture_warning()

    def _sync_gestures(self) -> None:
        p = self.profile
        self.gestures_row.setVisible(True)  # pad: flicks the other stick; cursor and vJoy: arrow keys
        kind = "pad" if is_x360(p.output) else "vjoy" if is_vjoy(p.output) else "cursor"
        self.gestures_box.setText(t(f"{kind}.gestures"))
        self.gestures_box.setToolTip(t(f"{'pad' if kind == 'pad' else 'cursor'}.gestures.tip"))
        targets = {"pad": ("stick", "dpad"), "vjoy": ("arrows", "buttons")}.get(kind)
        self.gesture_target_label.setVisible(targets is not None)
        self.gesture_target.setVisible(targets is not None)
        widgets = (self.gestures_box, self.gesture_threshold, self.gesture_window, self.gesture_target)
        for widget in widgets:
            widget.blockSignals(True)
        if targets is not None and self._gesture_target_kind != kind:
            self._gesture_target_kind = kind
            self.gesture_target.clear()
            for target in targets:
                self.gesture_target.addItem(t(f"{kind}.gestures.target.{target}"), target)
            self.gesture_target.setToolTip(t(f"{kind}.gestures.target.tip"))
        self.gesture_target.setCurrentIndex(max(self.gesture_target.findData(self._current_gesture_target()), 0))
        self.gestures_box.setChecked(p.pad_gestures)
        self.gesture_threshold.setValue(p.pad_gesture_pct)
        self.gesture_window.setValue(p.pad_gesture_ms)
        for widget in widgets:
            widget.blockSignals(False)
        self._enable_gesture_fields(p.pad_gestures, p.pad_gesture_pct, p.pad_gesture_ms)
        self._update_gesture_warning()

    def smoothing_changed(self) -> None:
        self.profile.smoothing = self.smoothing_box.isChecked()
        self.profile.smoothing_strength = self.smoothing_strength.value()
        self.smoothing_strength.setEnabled(self.profile.smoothing)
        self.smoothing_reset.setEnabled(self.profile.smoothing and self.profile.smoothing_strength != STRENGTH_DEFAULT)
        self.save_config()

    def _sync_smoothing(self) -> None:
        for widget in (self.smoothing_box, self.smoothing_strength):
            widget.blockSignals(True)
        self.smoothing_box.setChecked(self.profile.smoothing)
        self.smoothing_strength.setValue(self.profile.smoothing_strength)
        self.smoothing_strength.setEnabled(self.profile.smoothing)
        self.smoothing_reset.setEnabled(self.profile.smoothing and self.profile.smoothing_strength != STRENGTH_DEFAULT)
        for widget in (self.smoothing_box, self.smoothing_strength):
            widget.blockSignals(False)

    def _load_profile(self) -> None:
        self._loaded_output = self.profile.output
        self._fill_outputs()
        self._sync_relative()
        self._sync_stick()
        self._sync_velocity()
        self._sync_gestures()
        self._sync_smoothing()
        state = self._mapping_state()
        self.save_button.setEnabled(self._draft is not None)
        self.cancel_button.setEnabled(self._draft is not None)
        choices = CHOICES(self.profile.output)
        for name, cb in self.combos.items():
            cb.blockSignals(True)
            cb.clear()
            a = state["mapping"][name]

            def add_choices(joystick: bool) -> None:
                for i, (label, choice) in enumerate(choices):
                    if (choice.kind == "joy") == joystick:
                        cb.addItem(label, i)
                        if choice == a:
                            cb.setCurrentIndex(cb.count() - 1)

            add_choices(joystick=False)
            if a.kind == "key":
                cb.addItem(action_label(a), "current")
                cb.setCurrentIndex(cb.count() - 1)
            cb.addItem(key_choice(), "capture")
            add_choices(joystick=True)  # joystick buttons last (tab 2 only)
            cb.setMaxVisibleItems(cb.count())  # show every option without scrolling
            cb.blockSignals(False)
            box = self.turbo_boxes[name]
            box.blockSignals(True)
            box.setEnabled(a.kind in TURBO_KINDS)  # pause / offscreen shot / none: nothing to repeat
            box.setChecked(a.kind in TURBO_KINDS and name in state["turbo"])
            box.blockSignals(False)
        for spin, val in ((self.hold, state["hold"]), (self.settle, state["settle"]),
                          (self.turbo_hz, state["turbo_hz"])):
            spin.blockSignals(True)
            spin.setValue(val)
            spin.blockSignals(False)
        self._sync_reset_buttons()

    def _sync_reset_buttons(self) -> None:
        """'Przywróć' is active only while its field differs from the default."""
        for key, spin, default in (("offscreen_hold", self.hold, OFFSCREEN_HOLD_DEFAULT),
                                   ("offscreen_settle", self.settle, OFFSCREEN_SETTLE_DEFAULT),
                                   ("turbo_hz", self.turbo_hz, TURBO_HZ_DEFAULT)):
            self.reset_buttons[key].setEnabled(spin.value() != default)

    # slots ------------------------------------------------------------------------------
    def port_chosen(self) -> None:
        self.engine.assign(self.slot, self.port_combo.currentData())
        self.save_config()
        self._ports_shown = ()

    def mapping_chosen(self, name: str) -> None:
        state = self._mapping_state()
        mapping, data = dict(state["mapping"]), self.combos[name].currentData()
        if data == "capture":
            dlg = KeyCaptureDialog(self)
            if dlg.exec() and dlg.vk:
                mapping[name] = Action("key", f"0x{dlg.vk:02X}")
        elif isinstance(data, int):
            mapping[name] = CHOICES(self.profile.output)[data][1]
        turbo = [n for n in state["turbo"] if n != name or mapping[n].kind in TURBO_KINDS]
        self._set_draft({**state, "mapping": mapping, "turbo": turbo})  # applied only on Save
        self._load_profile()

    def timings_changed(self) -> None:
        self._set_draft({**self._mapping_state(), "hold": self.hold.value(), "settle": self.settle.value(),
                         "turbo_hz": self.turbo_hz.value()})
        self._sync_reset_buttons()

    def turbo_toggled(self, name: str) -> None:
        state = self._mapping_state()
        on = {n for n in state["turbo"] if n != name} | ({name} if self.turbo_boxes[name].isChecked() else set())
        self._set_draft({**state, "turbo": [n for n in INPUTS if n in on]})

    def fix_serial(self) -> None:
        """Set Windows' 'ignore serial number' flag for this gun model (UAC prompt); the gun must then be replugged."""
        exe, args = serial_ignore_command()
        self._serial_fix_result = "serial.fixed" if run_elevated(exe, args) else "serial.fix_failed"

    def start_calibration(self) -> None:
        if self.cal_window is not None or not self.port or self.engine.calibrating:
            return
        self._cal_monitor, _ = self.engine.monitor_for(self.slot)  # always the shared game monitor
        self.cal_window = CalibrationWindow(self.engine, self.port, self._cal_monitor, self._calibration_done)

    def _calibration_testable(self) -> bool:
        """A calibration made on the current game monitor (not missing, outdated or moved from another monitor)."""
        p = self.profile
        return (p.calibration is not None and not p.calibration_transferred
                and not self.engine.calibration_stale(self.slot))

    def start_calibration_test(self) -> None:
        """The 4 test targets with the saved calibration; nothing is changed."""
        if self.cal_window is not None or not self.port or self.engine.calibrating or not self._calibration_testable():
            return
        mon, _ = self.engine.monitor_for(self.slot)
        self.cal_window = CalibrationWindow(self.engine, self.port, mon, self._calibration_test_done,
                                            test_only=self.profile.calibration, smoothing=self.profile.smoothing,
                                            smoothing_strength=self.profile.smoothing_strength)

    def _calibration_test_done(self, _h) -> None:
        self.cal_window = None

    def _calibration_done(self, h) -> None:
        """Remember the calibration for the game monitor (replacing an older one for it)."""
        self.cal_window = None
        if h is not None:
            mon = getattr(self, "_cal_monitor", None) or self.engine.monitor_for(self.slot)[0]
            store_calibration(self.profile, mon, h)
            # the monitor we calibrated on is the game monitor now (covers unset / changed / unplugged ones)
            apply_game_monitor(self.engine.config, mon)
            for i in range(len(self.engine.config.slots)):
                self.engine.profile_changed(i)
            self.save_config()

    # periodic -----------------------------------------------------------------------------
    def _output_text(self) -> str:
        out = self.engine.output(self.slot)
        if is_vjoy(self.profile.output) and hasattr(out, "status"):
            st = out.status()
            color = "#2e7d32" if st == "ok" else "#757575" if st == "free" else "#c62828"
            return f"<span style='color:{color}'>vJoy: {t('vjoy.' + st, n=vjoy_device(self.profile.output))}</span>"
        if is_x360(self.profile.output) and hasattr(out, "status"):
            st = out.status()
            color = "#2e7d32" if st == "ok" else "#757575" if st == "free" else "#c62828"
            key = f"pad.{st}" if f"pad.{st}" in STRINGS else "pad.not_installed"
            return f"<span style='color:{color}'>{t('pad.status', status=t(key))}</span>"
        return ""


    def refresh(self) -> None:
        self._refresh_ports()
        # changed from the other tab (swap); the output list may already show it (refreshed on tab switch)
        if self._loaded_output != self.profile.output:
            self._draft = None  # the engine re-mapped this tab for its new output; old edits no longer apply
            self._loaded_for = object()
        output_text = self._output_text()
        self.output_status.setText(output_text)
        self.output_status.setVisible(bool(output_text))  # the cursor has no status line: no empty row
        self._update_gesture_warning()  # the vJoy device's button count may change meanwhile
        summary = self._advanced_summary_text()
        if self.advanced_summary.full_text() != summary:
            self.advanced_summary.setText(summary)
        self._update_mapping_toggle_text()
        if self._loaded_for != self.port:
            self._loaded_for = self.port
            self._load_profile()
        has_gun = self.port is not None
        self.cal_button.setEnabled(has_gun and not self.engine.calibrating)
        self.cal_test_button.setEnabled(has_gun and not self.engine.calibrating and self._calibration_testable())
        if not has_gun:
            self.serial_fix_button.setVisible(False)
            self.status.setText(t("gun.unassigned"))
            for w in (self.raw_label, self.screen_label):
                w.setText("—")
            for lamp in self.lamps.values():
                lamp.set_on(False)
            self.driver_info.setText("")
        else:
            state = self.engine.slot_state(self.slot)
            color = STATE_COLOR.get(state, "#757575")
            extra = f"<br><span style='color:#c62828'>HidHide: {self.engine.hidhide_error}</span>" \
                if self.engine.hidhide_error else ""
            note = f"<br><span style='color:#888'>{t(self.status_note_key)}</span>" if self.status_note_key else ""
            note += self._note()
            needs_fix = state == "needs_replug" and not serial_ignored()
            self.serial_fix_button.setVisible(needs_fix)
            if needs_fix:
                note += f"<br><span style='color:#c62828'>{t('serial.missing')}</span>"
            result = getattr(self, "_serial_fix_result", None)
            if result:
                note += f"<br><span style='color:#888'>{t(result)}</span>"
            self.status.setText(f"<b>{t('tab.gun_n', n=self.slot + 1)}</b> — {port_label(self.port, state)}"
                                f"<br>{t('state')} <span style='color:{color}'><b>{t('state.' + state)}</b></span>"
                                f"{extra}{note}")
            raw = self.engine.last_raw(self.port)
            self.raw_label.setText(f"x={raw.x}  y={raw.y}" if raw else "—")
            scr = self.engine.last_screen(self.slot)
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
        p = self.profile
        if p.calibration is None:
            self.cal_info.setText(t("cal.none"))
        elif self.engine.calibration_stale(self.slot):
            self.cal_info.setText(f"<span style='color:#c62828'>{t('cal.stale')}</span>")
        elif p.calibration_transferred:
            self.cal_info.setText(f"<span style='color:#f9a825'>{t('cal.transferred')}</span>")
        else:
            self.cal_info.setText(t("cal.ok", device=p.monitor.device, w=p.monitor.w, h=p.monitor.h))
