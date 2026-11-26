from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from gaime import APP_NAME
from gaime.hotkey import hotkey_text
from gaime.i18n import t
from gaime.ui.assets import status_icon



class Tray(QSystemTrayIcon):
    def __init__(self, engine, settings_window, app: QApplication):
        super().__init__()
        self.engine, self.settings = engine, settings_window
        self._app = app
        self._about = None
        self._last_user_pause = engine.is_paused_by("user")
        self.build_menu()
        self.activated.connect(lambda reason: self.show_settings()
                               if reason == QSystemTrayIcon.DoubleClick else None)
        self._timer = QTimer(self, interval=200, timeout=self.refresh)
        self._timer.start()
        self.refresh()
        self.show()

    def hotkey(self) -> str:
        return hotkey_text(*self.engine.config.pause_hotkey)

    def build_menu(self) -> None:
        menu = QMenu()
        menu.addAction(QAction(t("tray.settings"), menu, triggered=self.show_settings))
        self.calibrate_menu = menu.addMenu(t("calibrate"))
        self._calibrate_actions = []
        for i in range(len(self.engine.config.slots)):
            act = QAction(t("tab.gun_n", n=i + 1), self.calibrate_menu, triggered=lambda _c=False, s=i: self.calibrate(s))
            self.calibrate_menu.addAction(act)
            self._calibrate_actions.append(act)
        self.pause_action = QAction("", menu, triggered=self.toggle_pause)
        menu.addAction(self.pause_action)
        self.release_action = QAction("", menu, triggered=lambda: self.settings.toggle_release())
        menu.addAction(self.release_action)
        menu.addSeparator()
        menu.addAction(QAction(t("tray.about"), menu, triggered=self.show_about))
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
            self.showMessage(APP_NAME, text, self.icon(), ms)

    def toggle_pause(self) -> None:
        self.engine.set_paused("user", not self.engine.is_paused_by("user"))
        self.refresh()

    def show_about(self) -> None:
        from gaime.ui.about import AboutDialog
        self._about = AboutDialog()
        self._about.show()
        self._about.raise_()
        self._about.activateWindow()

    def show_settings(self) -> None:
        self.settings.show()
        self.settings.raise_()
        self.settings.activateWindow()
        for tab in self.settings.gun_tabs:
            tab.refresh()

    def calibrate(self, slot: int = 0) -> None:
        self.settings.gun_tabs[slot].refresh()
        self.settings.start_calibration(slot)

    def refresh(self) -> None:
        user_pause = self.engine.is_paused_by("user")
        if user_pause != self._last_user_pause:  # e.g. toggled by the global hotkey
            self._last_user_pause = user_pause
            self.notify(t("hotkey.paused", hotkey=self.hotkey()) if user_pause else t("hotkey.resumed"), ms=2500)
        states = [self.engine.slot_state(i) for i in range(len(self.engine.config.slots))]
        state = next((s for s in states if s == "active"), next((s for s in states if s != "unassigned"), None))
        paused = state == "active" and self.engine.paused
        parts = [t("tray.slot_state", n=i + 1, state=t("state." + s)) for i, s in enumerate(states)]
        tip = f"{APP_NAME.split()[0]} — " + " · ".join(parts)
        self.setToolTip(f"{tip} ({t('tray.paused').split(': ')[-1]})" if paused else tip)
        for act, s in zip(self._calibrate_actions, states):
            act.setEnabled(s != "unassigned" and not self.engine.calibrating)
        self.pause_action.setText(t("tray.resume" if user_pause else "tray.pause", hotkey=self.hotkey()))
        status = "warn" if paused or state in ("connecting", "needs_replug") else "ok" if state == "active" else "off"
        self.setIcon(status_icon(status))
        self.release_action.setText(t("take") if self.engine.released else t("release"))
