import ctypes
import os
import sys
import threading
import time
from pathlib import Path

ERROR_ACCESS_DENIED = 5
ERROR_ALREADY_EXISTS = 183
MUTEX_NAME = "GaimeLightgun"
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


def _acquire_instance(wait_s: float = 0.0):
    """The single-instance mutex, or None if another instance runs. Created by an elevated instance, the mutex
    cannot be opened by a normal one (access denied): that also means one is running. `wait_s`: a restarted
    instance waits for the old one to quit."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    deadline = time.monotonic() + wait_s
    while True:
        handle = k32.CreateMutexW(None, False, MUTEX_NAME)
        err = ctypes.get_last_error()
        if handle and err != ERROR_ALREADY_EXISTS:
            return handle
        if handle:
            k32.CloseHandle(ctypes.c_void_p(handle))
        if time.monotonic() >= deadline or err not in (ERROR_ALREADY_EXISTS, ERROR_ACCESS_DENIED):
            return None
        time.sleep(0.2)


def _release_instance(handle) -> None:
    ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(handle))


def main() -> int:
    ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2))
    from gaime import elevation

    mutex = _acquire_instance(wait_s=15.0 if elevation.RESTARTED_ARG in sys.argv else 0.0)
    if mutex is None:
        return 0

    from gaime import APP_NAME, autostart, config as cfgmod, i18n

    path = cfgmod.default_path()
    cfg = cfgmod.load(path)
    elevation_declined = False
    if elevation.should_elevate(cfg.run_as_admin, elevation.is_elevated(), sys.argv):
        _release_instance(mutex)  # the elevated instance takes it over
        if elevation.relaunch_elevated([elevation.RESTARTED_ARG, elevation.NO_ELEVATE_ARG]):
            return 0
        mutex = _acquire_instance()
        if mutex is None:
            return 0
        elevation_declined = True  # UAC declined: run without the rights

    from PySide6.QtWidgets import QApplication, QMessageBox
    from gaime.engine import Engine
    from gaime.hidhide import HidHide
    from gaime.hotkey import hotkey_text
    from gaime.keys import GlobalHotkey, GunKeyListener
    from gaime.ui.settings_window import SettingsWindow
    from gaime.ui.tray import Tray

    app = QApplication(sys.argv)
    from gaime.ui.assets import app_icon
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(False)
    i18n.set_language(cfg.language or i18n.system_language())
    hidhide = HidHide()
    if not hidhide.is_installed():
        QMessageBox.critical(None, APP_NAME, i18n.t("hidhide.missing"))
        return 1

    save_lock = threading.Lock()  # the pause hotkey saves from its own thread

    def save():
        try:
            with save_lock:
                cfgmod.save(cfg, path)
        except OSError:
            pass  # unwritable APPDATA must not crash the app; settings stay in memory

    engine = Engine(cfg, hidhide, app_paths=_whitelist_paths(), on_config_changed=save)
    keys = GunKeyListener(engine.on_key)
    keys.start()
    engine.start()
    save()

    from PySide6.QtCore import QTimer
    poll = QTimer(interval=1000, timeout=engine.poll_devices)
    poll.start()

    holder = {}

    def restart_elevated() -> bool:
        """Start an elevated instance (it waits for this one to quit) and quit; False if UAC was declined."""
        if not elevation.relaunch_elevated([elevation.RESTARTED_ARG, elevation.NO_ELEVATE_ARG]):
            return False
        app.quit()
        return True

    def make_settings():
        return SettingsWindow(engine, save, autostart, _autostart_cmd(), on_language=change_language,
                              on_hotkey=change_hotkey, on_restart_elevated=restart_elevated)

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
    if elevation_declined:
        tray.notify(i18n.t("run_as_admin.declined"), important=True)
    if cfg.start_minimized:
        tray.notify(i18n.t("tray.started"))
    else:
        tray.show_settings()
    if sys.stdout:
        print(i18n.t("tray.started"), flush=True)
    code = app.exec()
    engine.stop()
    keys.stop()
    holder["hotkey"].stop()
    _release_instance(mutex)
    return code


if __name__ == "__main__":
    sys.exit(main())
