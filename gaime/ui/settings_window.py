from typing import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QPushButton, QSpinBox, QTabWidget, QVBoxLayout,
                               QWidget)

from gaime.config import Action
from gaime.constants import INPUTS
from gaime.geometry import list_monitors
from gaime.ui.calibration_window import CalibrationWindow
from gaime.ui.labels import CHOICES, INPUT_LABELS, KEY_CHOICE, action_label

STATE_TEXT = {
    "active": ("aktywny", "#2e7d32"),
    "connecting": ("łączenie…", "#f9a825"),
    "needs_replug": ("odłącz i podłącz pistolet ponownie", "#c62828"),
    "disconnected": ("odłączony", "#757575"),
    "released": ("oddany Windows (program go nie używa)", "#757575"),
}


class KeyCaptureDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Wybierz klawisz")
        self.vk = None
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Naciśnij klawisz, który ma wysyłać ten przycisk."))
        cancel = QPushButton("Anuluj")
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


class SettingsWindow(QWidget):
    def __init__(self, engine, save_config: Callable[[], None], autostart_api, autostart_cmd: str):
        super().__init__()
        self.engine, self.save_config = engine, save_config
        self.autostart, self.autostart_cmd = autostart_api, autostart_cmd
        self.port: str | None = None
        self.cal_window = None
        self.setWindowTitle("GAIME Lightgun — ustawienia")
        self.resize(560, 620)

        self.tabs = QTabWidget()
        root = QVBoxLayout(self)
        root.addWidget(self.tabs)
        gun_tab = QWidget()
        self.tabs.addTab(gun_tab, "Pistolet")
        from gaime.ui.camera_tab import CameraTab
        self.tabs.addTab(CameraTab(), "Kamera")
        lay = QVBoxLayout(gun_tab)

        self.status = QLabel()
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

        live = QGroupBox("Na żywo")
        g = QGridLayout(live)
        self.raw_label, self.screen_label = QLabel("—"), QLabel("—")
        g.addWidget(QLabel("Surowa pozycja:"), 0, 0)
        g.addWidget(self.raw_label, 0, 1, 1, 4)
        g.addWidget(QLabel("Na ekranie:"), 1, 0)
        g.addWidget(self.screen_label, 1, 1, 1, 4)
        self.lamps = {name: Lamp(INPUT_LABELS[name]) for name in INPUTS}
        for i, name in enumerate(INPUTS):
            g.addWidget(self.lamps[name], 2, i)
        lay.addWidget(live)

        cal = QGroupBox("Kalibracja")
        c = QVBoxLayout(cal)
        row = QHBoxLayout()
        self.monitor_combo = QComboBox()
        row.addWidget(QLabel("Monitor gry:"))
        row.addWidget(self.monitor_combo, 1)
        self.cal_button = QPushButton("Kalibruj")
        self.cal_button.clicked.connect(self.start_calibration)
        row.addWidget(self.cal_button)
        c.addLayout(row)
        self.cal_info = QLabel()
        self.cal_info.setWordWrap(True)
        c.addWidget(self.cal_info)
        lay.addWidget(cal)

        mp = QGroupBox("Mapowanie przycisków")
        f = QFormLayout(mp)
        self.combos: dict[str, QComboBox] = {}
        for name in INPUTS:
            cb = QComboBox()
            cb.activated.connect(lambda _i, n=name: self.mapping_chosen(n))
            self.combos[name] = cb
            f.addRow(INPUT_LABELS[name] + ":", cb)
        self.hold = QSpinBox(minimum=10, maximum=500, suffix=" ms")
        self.settle = QSpinBox(minimum=0, maximum=500, suffix=" ms")
        self.hold.valueChanged.connect(self.timings_changed)
        self.settle.valueChanged.connect(self.timings_changed)
        f.addRow("Strzał poza ekran — przytrzymanie:", self.hold)
        f.addRow("Strzał poza ekran — odczekanie:", self.settle)
        note = QLabel("Oryginalne klawisze pistoletu (Spacja, B, C, Q) zawsze docierają do Windows.")
        note.setWordWrap(True)
        note.setStyleSheet("color:#888;")
        f.addRow(note)
        lay.addWidget(mp)

        bottom = QHBoxLayout()
        self.autostart_box = QCheckBox("Uruchamiaj z Windows")
        self.autostart_box.setChecked(self.autostart.is_enabled())
        self.autostart_box.toggled.connect(self.autostart_toggled)
        bottom.addWidget(self.autostart_box)
        bottom.addStretch(1)
        self.release_button = QPushButton()
        self.release_button.clicked.connect(self.toggle_release)
        bottom.addWidget(self.release_button)
        lay.addLayout(bottom)
        lay.addStretch(1)

        self._timer = QTimer(self, interval=33, timeout=self.refresh)
        self._timer.start()
        self.refresh()

    # helpers ---------------------------------------------------------------------------
    def profile(self):
        return self.engine.config.profiles.get(self.port) if self.port else None

    def _load_profile(self) -> None:
        p = self.profile()
        enabled = p is not None
        for w in (*self.combos.values(), self.hold, self.settle, self.cal_button, self.monitor_combo):
            w.setEnabled(enabled)
        self.monitor_combo.clear()
        self._monitors = list_monitors()
        for m in self._monitors:
            self.monitor_combo.addItem(f"{m.device}  {m.w}x{m.h}{'  (główny)' if m.primary else ''}", m.device)
        if not p:
            return
        cur, _ = self.engine.monitor_for(self.port)
        idx = self.monitor_combo.findData(cur.device)
        self.monitor_combo.setCurrentIndex(max(idx, 0))
        for name, cb in self.combos.items():
            cb.blockSignals(True)
            cb.clear()
            for label, _a in CHOICES:
                cb.addItem(label)
            cb.addItem(KEY_CHOICE)
            a = p.mapping[name]
            if a.kind == "key":
                cb.insertItem(len(CHOICES), action_label(a))
                cb.setCurrentIndex(len(CHOICES))
            else:
                cb.setCurrentText(action_label(a))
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
        p, cb = self.profile(), self.combos[name]
        text = cb.currentText()
        if text == KEY_CHOICE:
            dlg = KeyCaptureDialog(self)
            if dlg.exec() and dlg.vk:
                p.mapping[name] = Action("key", f"0x{dlg.vk:02X}")
        elif not text.startswith("Klawisz:"):
            p.mapping[name] = dict(CHOICES)[text]
        self._changed()
        self._load_profile()

    def timings_changed(self) -> None:
        p = self.profile()
        if p:
            p.offscreen_hold_ms, p.offscreen_settle_ms = self.hold.value(), self.settle.value()
            self._changed()

    def autostart_toggled(self, on: bool) -> None:
        if on:
            self.autostart.enable(self.autostart_cmd)
        else:
            self.autostart.disable()

    def toggle_release(self) -> None:
        if self.engine.released:
            self.engine.resume_guns()
            self.status_note = "Pistolet przejęty. Jeśli stan to „odłącz i podłącz”, podłącz go ponownie."
        else:
            self.engine.release_guns()
            self.status_note = "Pistolet oddany Windows. Odłącz i podłącz go, aby znów działał jak zwykły dotyk."

    def start_calibration(self) -> None:
        if self.cal_window is not None or not self.port:
            return
        dev = self.monitor_combo.currentData()
        mon = next((m for m in self._monitors if m.device == dev), self._monitors[0])
        port = self.port

        def done(result):
            self.cal_window = None
            if result is not None:
                p = self.engine.config.profiles[port]
                p.calibration, p.correction = result
                p.monitor = mon
                self._changed()

        self.cal_window = CalibrationWindow(self.engine, port, mon, done)

    status_note = ""

    def refresh(self) -> None:
        port = self.engine.active_port()
        if port is None and self.engine.config.profiles:
            port = next(iter(self.engine.config.profiles))
        if port != self.port:
            self.port = port
            self._load_profile()
        self.release_button.setText("Przejmij pistolet" if self.engine.released else "Oddaj pistolet Windows")
        if not self.port:
            self.status.setText("Nie wykryto pistoletu GAIME. Podłącz go do USB.")
            return
        state = self.engine.status().get(self.port, "disconnected")
        text, color = STATE_TEXT.get(state, (state, "#757575"))
        extra = f"<br><span style='color:#c62828'>HidHide: {self.engine.hidhide_error}</span>" if self.engine.hidhide_error else ""
        note = f"<br><span style='color:#888'>{self.status_note}</span>" if self.status_note else ""
        self.status.setText(f"<b>{self.engine.config.profiles[self.port].name}</b> — port {self.port}<br>"
                            f"Stan: <span style='color:{color}'><b>{text}</b></span>{extra}{note}")
        raw = self.engine.last_raw(self.port)
        self.raw_label.setText(f"x={raw.x}  y={raw.y}" if raw else "—")
        scr = self.engine.last_screen(self.port)
        self.screen_label.setText(f"x={scr[0]:.0f}  y={scr[1]:.0f}" if scr else "—")
        btn = self.engine.buttons(self.port)
        for name, lamp in self.lamps.items():
            lamp.set_on(btn.get(name, False))
        p = self.profile()
        if p.calibration is None:
            self.cal_info.setText("Brak kalibracji — pozycja liczona w przybliżeniu. Skalibruj pistolet.")
        elif self.engine.calibration_stale(self.port):
            self.cal_info.setText("<span style='color:#c62828'>Monitor zmienił się od kalibracji — skalibruj ponownie.</span>")
        else:
            self.cal_info.setText(f"Skalibrowany do {p.monitor.device} ({p.monitor.w}x{p.monitor.h}).")
