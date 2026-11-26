import ctypes
import os
import sys
from pathlib import Path

ERROR_ALREADY_EXISTS = 183
DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4


def _whitelist_paths() -> list[str]:
    """Executables HidHide must let see the gun (venv launchers spawn the base interpreter)."""
    paths = []
    for exe in (sys.executable, getattr(sys, "_base_executable", sys.executable)):
        d, name = os.path.split(exe)
        paths.append(exe)
        if name.lower() in ("python.exe", "pythonw.exe"):
            paths += [os.path.join(d, "python.exe"), os.path.join(d, "pythonw.exe")]
    return sorted({os.path.normcase(os.path.abspath(p)): p for p in paths if os.path.isfile(p)}.values())


def _autostart_cmd() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    exe_dir = os.path.dirname(sys.executable)
    pythonw = os.path.join(exe_dir, "pythonw.exe")
    launcher = Path(__file__).resolve().parents[1] / "run_gaime.pyw"
    return f'"{pythonw if os.path.isfile(pythonw) else sys.executable}" "{launcher}"'


def main() -> int:
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2))
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "GaimeLightgun")
    if ctypes.windll.kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        return 0

    from PySide6.QtWidgets import QApplication, QMessageBox

    from gaime import autostart, config as cfgmod, i18n
    from gaime.engine import Engine
    from gaime.hidhide import HidHide
    from gaime.hotkey import hotkey_text
    from gaime.keys import GlobalHotkey, GunKeyListener
    from gaime.output_cursor import CursorOutput
    from gaime.ui.settings_window import SettingsWindow
    from gaime.ui.tray import Tray

    app = QApplication(sys.argv)
    from gaime.ui.assets import app_icon
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(False)
    path = cfgmod.default_path()
    cfg = cfgmod.load(path)
    i18n.set_language(cfg.language)
    hidhide = HidHide()
    if not hidhide.is_installed():
        QMessageBox.critical(None, "GAIME Lightgun", i18n.t("hidhide.missing"))
        return 1

    def save():
        try:
            cfgmod.save(cfg, path)
        except OSError:
            pass  # unwritable APPDATA must not crash the app; settings stay in memory

    from gaime.output_vjoy import VJoyOutput
    engine = Engine(cfg, hidhide, [CursorOutput(), VJoyOutput(1)], app_paths=_whitelist_paths(),
                    on_config_changed=save)
    keys = GunKeyListener(engine.on_key)
    keys.start()
    engine.start()
    save()

    from PySide6.QtCore import QTimer
    poll = QTimer(interval=1000, timeout=engine.poll_devices)
    poll.start()

    holder = {}

    def make_settings():
        return SettingsWindow(engine, save, autostart, _autostart_cmd(), on_language=change_language,
                              on_hotkey=change_hotkey)

    def change_hotkey(mods, vk):
        """Re-register the global pause shortcut; keep the old one if the new one is taken."""
        old = holder.get("hotkey")
        if old:
            old.stop()
        new = GlobalHotkey(engine.toggle_user_pause, modifiers=mods, vk=vk)
        if new.start():
            holder["hotkey"] = new
            return True
        if old:
            again = GlobalHotkey(engine.toggle_user_pause, *cfg.pause_hotkey)
            again.start()
            holder["hotkey"] = again
        return False

    def change_language(code):
        cfg.language = code
        i18n.set_language(code)
        save()
        old = holder["settings"]
        geo, visible = old.geometry(), old.isVisible()
        old.shutdown()
        old.close()
        old.deleteLater()
        holder["settings"] = make_settings()
        holder["settings"].setGeometry(geo)
        tray.set_settings(holder["settings"])
        if visible:
            tray.show_settings()

    holder["settings"] = make_settings()
    tray = Tray(engine, holder["settings"], app)
    holder["hotkey"] = GlobalHotkey(engine.toggle_user_pause, *cfg.pause_hotkey)
    if not holder["hotkey"].start():
        tray.notify(i18n.t("hotkey.taken", hotkey=hotkey_text(*cfg.pause_hotkey)), important=True)
    if all(p.calibration is None for p in cfg.slots):
        tray.show_settings()
    else:
        tray.notify(i18n.t("tray.started"))
    if sys.stdout:
        print(i18n.t("tray.started"), flush=True)
    code = app.exec()
    engine.stop()
    keys.stop()
    holder["hotkey"].stop()
    ctypes.windll.kernel32.CloseHandle(mutex)
    return code


if __name__ == "__main__":
    sys.exit(main())
