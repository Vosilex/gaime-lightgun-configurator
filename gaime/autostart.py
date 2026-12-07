import winreg

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "GaimeLightgun"


def enable(cmd: str, key_path: str = RUN_KEY) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as k:
        winreg.SetValueEx(k, VALUE_NAME, 0, winreg.REG_SZ, cmd)


def disable(key_path: str = RUN_KEY) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, VALUE_NAME)
    except FileNotFoundError:
        pass


def apply(on: bool, admin: bool, cmd: str, elevated: bool, task=None, run_elevated=None,
          key_path: str = RUN_KEY) -> bool:
    """Start with Windows normally (Run key) or as administrator (a logon task with the highest rights: a Run entry
    would ask UAC at every logon). False if the task could not be changed (UAC declined)."""
    if task is None:
        from gaime import elevation as task
    if on and admin:
        if not task.create_task(elevated, run_elevated):
            return False
        disable(key_path)
        return True
    if task.task_exists() and not task.delete_task(elevated, run_elevated):
        return False
    if on:
        enable(cmd, key_path)
    else:
        disable(key_path)
    return True


def is_on(task=None, key_path: str = RUN_KEY) -> bool:
    """Starts with Windows either way (Run key or the administrator task)."""
    if task is None:
        from gaime import elevation as task
    return is_enabled(key_path) or task.task_exists()


def is_enabled(key_path: str = RUN_KEY) -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as k:
            winreg.QueryValueEx(k, VALUE_NAME)
            return True
    except FileNotFoundError:
        return False
