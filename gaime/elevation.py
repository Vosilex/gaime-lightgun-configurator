"""Running as administrator. Windows silently drops SendInput aimed at a window of a process with higher rights
(UIPI), so games started as administrator (e.g. House of the Dead Remake) ignore the cursor output and mapped keys
of a non-elevated GaimeLightgun. With the option on, the program restarts itself elevated (UAC prompt); starting
with Windows then goes through a Task Scheduler task with the highest rights, which needs no prompt at logon."""
import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys
import tempfile
from pathlib import Path

TASK_NAME = "GaimeLightgun"
RESTARTED_ARG = "--restarted"  # the new instance waits for the old one to let go of the single-instance mutex
NO_ELEVATE_ARG = "--no-elevate"  # elevation was already tried (declined UAC): do not ask again in a loop
CREATE_NO_WINDOW = 0x08000000


def is_elevated() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def launch_parts() -> tuple[str, list[str]]:
    """The program and its arguments, to start it again (frozen exe, or pythonw + the launcher script)."""
    if getattr(sys, "frozen", False):
        return sys.executable, []
    exe_dir = os.path.dirname(sys.executable)
    pythonw = os.path.join(exe_dir, "pythonw.exe")
    launcher = Path(__file__).resolve().parents[1] / "run_gaime.pyw"
    return (pythonw if os.path.isfile(pythonw) else sys.executable), [str(launcher)]


def _quote(args: list[str]) -> str:
    return subprocess.list2cmdline(args)


def shell_runas(exe: str, args: list[str]) -> bool:
    """Start `exe` elevated (UAC prompt) without waiting; False if the prompt was declined or failed."""
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    shell32.ShellExecuteW.argtypes = [wt.HWND, wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, wt.LPCWSTR, ctypes.c_int]
    shell32.ShellExecuteW.restype = ctypes.c_void_p
    SW_SHOWNORMAL = 1
    result = shell32.ShellExecuteW(None, "runas", exe, _quote(args), None, SW_SHOWNORMAL)
    return (result or 0) > 32


def relaunch_elevated(extra: list[str], runas=shell_runas) -> bool:
    """Start a new elevated instance of the program (with `extra` arguments); True if it started."""
    exe, args = launch_parts()
    passed = [a for a in sys.argv[1:] if a not in (RESTARTED_ARG, NO_ELEVATE_ARG)]
    return runas(exe, args + passed + extra)


def should_elevate(run_as_admin: bool, elevated: bool, argv: list[str]) -> bool:
    return run_as_admin and not elevated and NO_ELEVATE_ARG not in argv


# Start with Windows as administrator: a logon task with the highest rights ------------------------------------
def task_xml(exe: str, args: list[str], user: str) -> str:
    from xml.sax.saxutils import escape
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>GAIME Lightgun (start with Windows as administrator)</Description></RegistrationInfo>
  <Triggers><LogonTrigger><Enabled>true</Enabled><UserId>{escape(user)}</UserId></LogonTrigger></Triggers>
  <Principals><Principal id="Author"><UserId>{escape(user)}</UserId><LogonType>InteractiveToken</LogonType>
    <RunLevel>HighestAvailable</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author"><Exec><Command>{escape(exe)}</Command><Arguments>{escape(_quote(args))}</Arguments></Exec></Actions>
</Task>
"""


def current_user() -> str:
    domain, name = os.environ.get("USERDOMAIN", ""), os.environ.get("USERNAME", "")
    return f"{domain}\\{name}" if domain else name


def _schtasks(args: list[str], elevated: bool, run_elevated=None) -> bool:
    """Run schtasks.exe with `args`: directly when elevated, else through a UAC prompt."""
    if elevated:
        r = subprocess.run(["schtasks.exe"] + args, capture_output=True, creationflags=CREATE_NO_WINDOW)
        return r.returncode == 0
    if run_elevated is None:
        from gaime.devices import run_elevated
    return run_elevated("schtasks.exe", _quote(args))


def task_exists() -> bool:
    r = subprocess.run(["schtasks.exe", "/Query", "/TN", TASK_NAME], capture_output=True,
                       creationflags=CREATE_NO_WINDOW)
    return r.returncode == 0


def create_task(elevated: bool, run_elevated=None) -> bool:
    exe, args = launch_parts()
    fd, path = tempfile.mkstemp(suffix=".xml", prefix="gaime_task_")
    try:
        with os.fdopen(fd, "w", encoding="utf-16") as f:
            f.write(task_xml(exe, args, current_user()))
        return _schtasks(["/Create", "/TN", TASK_NAME, "/XML", path, "/F"], elevated, run_elevated)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def delete_task(elevated: bool, run_elevated=None) -> bool:
    return _schtasks(["/Delete", "/TN", TASK_NAME, "/F"], elevated, run_elevated)
