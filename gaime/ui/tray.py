from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from gaime.i18n import t

TOOLTIP_STATES = ("active", "connecting", "needs_replug", "released", "disconnected")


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
        self._app = app
        self._last_user_pause = engine.is_paused_by("user")
        self.build_menu()
        self.activated.connect(lambda reason: self.show_settings()
                               if reason == QSystemTrayIcon.DoubleClick else None)
        self._timer = QTimer(self, interval=200, timeout=self.refresh)
        self._timer.start()
        self.refresh()
        self.show()

    def build_menu(self) -> None:
        menu = QMenu()
        menu.addAction(QAction(t("tray.settings"), menu, triggered=self.show_settings))
        menu.addAction(QAction(t("calibrate"), menu, triggered=self.calibrate))
        self.pause_action = QAction("", menu, triggered=self.toggle_pause)
        menu.addAction(self.pause_action)
        self.release_action = QAction("", menu, triggered=lambda: self.settings.toggle_release())
        menu.addAction(self.release_action)
        menu.addSeparator()
        menu.addAction(QAction(t("tray.quit"), menu, triggered=self._app.quit))
        self._menu = menu
        self.setContextMenu(menu)

    def set_settings(self, settings_window) -> None:
        self.settings = settings_window
        self.build_menu()
        self.refresh()

    def notify(self, text: str, ms: int = 6000, important: bool = False) -> None:
        """Windows tray notification; ordinary ones obey the 'disable notifications' setting."""
        if important or self.engine.config.notifications:
            self.showMessage("GAIME Lightgun", text, self.icon(), ms)

    def toggle_pause(self) -> None:
        self.engine.set_paused("user", not self.engine.is_paused_by("user"))
        self.refresh()

    def show_settings(self) -> None:
        self.settings.show()
        self.settings.raise_()
        self.settings.activateWindow()

    def calibrate(self) -> None:
        self.settings.refresh()
        self.settings.start_calibration()

    def refresh(self) -> None:
        user_pause = self.engine.is_paused_by("user")
        if user_pause != self._last_user_pause:  # e.g. toggled by the global hotkey
            self._last_user_pause = user_pause
            self.notify(t("hotkey.paused" if user_pause else "hotkey.resumed"), ms=2500)
        port = self.engine.active_port()
        state = self.engine.status().get(port) if port else None
        if state == "active" and self.engine.paused:
            self.setToolTip(t("tray.paused"))
        else:
            self.setToolTip(t(f"tray.{state}") if state in TOOLTIP_STATES else t("tray.none"))
        self.pause_action.setText(t("tray.resume") if self.engine.is_paused_by("user") else t("tray.pause"))
        self.setIcon(self._icons["warn" if state == "active" and self.engine.paused else "ok" if state == "active" else "warn" if state in ("connecting", "needs_replug")
                                 else "off"])
        self.release_action.setText(t("take") if self.engine.released else t("release"))
