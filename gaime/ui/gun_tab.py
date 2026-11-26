"""One settings tab per gun slot: gun selector, output, live view, calibration, mapping."""
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
                               QPushButton, QSpinBox, QVBoxLayout, QWidget)

from gaime.calibration import retarget_homography
from gaime.config import Action, is_vjoy, vjoy_device
from gaime.output_vjoy import existing_devices
from gaime.constants import INPUTS
from gaime.geometry import list_monitors
from gaime.i18n import t
from gaime.ui.calibration_window import CalibrationWindow
from gaime.ui.labels import CHOICES, action_label, input_label, key_choice, port_label
from gaime.winusb_keys import is_winusb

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
    def __init__(self, engine, slot: int, save_config: Callable[[], None], note: Callable[[], str] = lambda: ""):
        super().__init__()
        self.engine, self.slot, self.save_config, self._note = engine, slot, save_config, note
        self.cal_window = None
        self.status_note_key = ""
        self._loaded_for: object = object()  # forces the first _load_profile
        self._ports_shown: tuple = ()
        lay = QVBoxLayout(self)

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
        lay.addLayout(top)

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
        self.offscreen_hints: dict[str, QLabel] = {}
        for name in INPUTS:
            cb = QComboBox()
            cb.activated.connect(lambda _i, n=name: self.mapping_chosen(n))
            self.combos[name] = cb
            f.addRow(input_label(name) + ":", cb)
            hint = QLabel(t("offscreen.vjoy_hint"))  # gun 2: offscreen shot is a joystick button
            hint.setWordWrap(True)
            hint.setStyleSheet("color:#888;")
            hint.setVisible(False)
            self.offscreen_hints[name] = hint
            f.addRow("", hint)
        self.hold = QSpinBox(minimum=10, maximum=500, suffix=" ms")
        self.settle = QSpinBox(minimum=0, maximum=500, suffix=" ms")
        self.hold.valueChanged.connect(self.timings_changed)
        self.settle.valueChanged.connect(self.timings_changed)
        f.addRow(t("offscreen_hold"), self.hold)
        f.addRow(t("offscreen_settle"), self.settle)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.cancel_button = QPushButton(t("mapping.cancel"))
        self.cancel_button.clicked.connect(self.cancel_mapping)
        buttons.addWidget(self.cancel_button)
        self.save_button = QPushButton(t("mapping.save"))
        self.save_button.clicked.connect(self.save_mapping)
        buttons.addWidget(self.save_button)
        f.addRow(buttons)
        self.driver_info = QLabel()
        self.driver_info.setWordWrap(True)
        self.driver_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        f.addRow(self.driver_info)
        lay.addWidget(mp)
        self._draft: dict | None = None  # unsaved mapping edits (mapping / hold / settle)
        lay.addStretch(1)
        self.refresh()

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
        p = self.profile
        return {"mapping": dict(p.mapping), "hold": p.offscreen_hold_ms, "settle": p.offscreen_settle_ms}

    def _set_draft(self, draft: dict) -> None:
        p = self.profile
        saved = {"mapping": dict(p.mapping), "hold": p.offscreen_hold_ms, "settle": p.offscreen_settle_ms}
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
        self._set_draft(self._mapping_state())
        self._changed()

    def cancel_mapping(self) -> None:
        self._draft = None
        self._set_draft(self._mapping_state())
        self._load_profile()

    def _fill_outputs(self) -> None:
        devices = sorted(set(existing_devices() or [1]) | ({vjoy_device(self.profile.output)} - {None}))
        self.output_combo.blockSignals(True)
        self.output_combo.clear()
        self.output_combo.addItem(t("gun.output.cursor"), "cursor")
        for n in devices:
            self.output_combo.addItem(t("gun.output.vjoy_n", n=n), f"vjoy:{n}")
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

    def _load_profile(self) -> None:
        self._fill_outputs()
        state = self._mapping_state()
        self.save_button.setEnabled(self._draft is not None)
        self.cancel_button.setEnabled(self._draft is not None)
        self.monitor_combo.clear()
        self._monitors = list_monitors()
        for m in self._monitors:
            suffix = f"  {t('primary')}" if m.primary else ""
            self.monitor_combo.addItem(f"{m.device}  {m.w}x{m.h}{suffix}", m.device)
        cur, _ = self.engine.monitor_for(self.slot)
        self.monitor_combo.setCurrentIndex(max(self.monitor_combo.findData(cur.device), 0))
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
            self.offscreen_hints[name].setVisible(is_vjoy(self.profile.output) and a.kind == "offscreen")
        for spin, val in ((self.hold, state["hold"]), (self.settle, state["settle"])):
            spin.blockSignals(True)
            spin.setValue(val)
            spin.blockSignals(False)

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
        self._set_draft({**state, "mapping": mapping})  # applied only on Save
        self._load_profile()

    def monitor_chosen(self) -> None:
        """Game monitor changed: move the gun there now, carrying the calibration over as screen fractions."""
        p = self.profile
        new = next((m for m in self._monitors if m.device == self.monitor_combo.currentData()), None)
        if new is None:
            return
        old = p.monitor or self.engine.monitor_for(self.slot)[0]
        if new == old:
            return
        if p.calibration:
            p.calibration = retarget_homography(p.calibration, (old.x, old.y, old.w, old.h),
                                                (new.x, new.y, new.w, new.h))
            self.status_note_key = "note.recalibrate_size" if (old.w, old.h) != (new.w, new.h) else ""
        p.monitor = new
        self._changed()

    def timings_changed(self) -> None:
        self._set_draft({**self._mapping_state(), "hold": self.hold.value(), "settle": self.settle.value()})

    def start_calibration(self) -> None:
        if self.cal_window is not None or not self.port or self.engine.calibrating:
            return
        dev = self.monitor_combo.currentData()
        mon = next((m for m in self._monitors if m.device == dev), self._monitors[0])
        slot = self.slot

        def done(h):
            self.cal_window = None
            if h is not None:
                p = self.engine.config.slots[slot]
                p.calibration, p.monitor = h, mon
                self._changed()

        self.cal_window = CalibrationWindow(self.engine, self.port, mon, done)

    # periodic -----------------------------------------------------------------------------
    def _output_text(self) -> str:
        out = self.engine.output(self.slot)
        if is_vjoy(self.profile.output) and hasattr(out, "status"):
            st = out.status()
            color = "#2e7d32" if st == "ok" else "#757575" if st == "free" else "#c62828"
            return f"<span style='color:{color}'>vJoy: {t('vjoy.' + st, n=vjoy_device(self.profile.output))}</span>"
        return ""


    def refresh(self) -> None:
        self._refresh_ports()
        if self.output_combo.currentData() != self.profile.output:  # changed from the other tab (swap)
            self._draft = None  # the engine re-mapped this tab for its new output; old edits no longer apply
            self._loaded_for = object()
        self.output_status.setText(self._output_text())
        if self._loaded_for != self.port:
            self._loaded_for = self.port
            self._load_profile()
        has_gun = self.port is not None
        self.cal_button.setEnabled(has_gun and not self.engine.calibrating)
        if not has_gun:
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
            self.status.setText(f"<b>{self.profile.name}</b> — {port_label(self.port, state)}"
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
        else:
            self.cal_info.setText(t("cal.ok", device=p.monitor.device, w=p.monitor.w, h=p.monitor.h))
