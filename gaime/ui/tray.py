from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

TOOLTIP = {
    "active": "GAIME: aktywny",
    "connecting": "GAIME: łączenie…",
    "needs_replug": "GAIME: wymaga ponownego podłączenia",
    "released": "GAIME: pistolet oddany Windows",
}


def make_icon(color: str) -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(QColor(0, 0, 0, 0))
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(color), 6))
    p.drawEllipse(10, 10, 44, 44)
    p.drawLine(32, 2, 32, 22)
    p.drawLine(32, 42, 32, 62)
    p.drawLine(2, 32, 22, 32)
    p.drawLine(42, 32, 62, 32)
    p.end()
    return QIcon(pm)


class Tray(QSystemTrayIcon):
    def __init__(self, engine, settings_window, app: QApplication):
        super().__init__()
        self.engine, self.settings = engine, settings_window
        self._icons = {"ok": make_icon("#43a047"), "warn": make_icon("#f9a825"), "off": make_icon("#9e9e9e")}
        menu = QMenu()
        menu.addAction(QAction("Ustawienia", menu, triggered=self.show_settings))
        menu.addAction(QAction("Kalibruj", menu, triggered=self.calibrate))
        self.release_action = QAction("", menu, triggered=self.settings.toggle_release)
        menu.addAction(self.release_action)
        menu.addSeparator()
        menu.addAction(QAction("Wyjście", menu, triggered=app.quit))
        self.setContextMenu(menu)
        self.activated.connect(lambda reason: self.show_settings()
                               if reason == QSystemTrayIcon.DoubleClick else None)
        self._timer = QTimer(self, interval=500, timeout=self.refresh)
        self._timer.start()
        self.refresh()
        self.show()

    def show_settings(self) -> None:
        self.settings.show()
        self.settings.raise_()
        self.settings.activateWindow()

    def calibrate(self) -> None:
        self.settings.refresh()
        self.settings.start_calibration()

    def refresh(self) -> None:
        port = self.engine.active_port()
        state = self.engine.status().get(port) if port else None
        self.setToolTip(TOOLTIP.get(state, "GAIME: brak pistoletu"))
        self.setIcon(self._icons["ok" if state == "active" else "warn" if state in ("connecting", "needs_replug")
                                 else "off"])
        self.release_action.setText("Przejmij pistolet" if self.engine.released else "Oddaj pistolet Windows")
