import winreg

import pytest

from gaime import autostart

TEST_KEY = r"Software\GaimeLightgunTest\Run"


@pytest.fixture
def key():
    yield TEST_KEY
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, TEST_KEY)
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, r"Software\GaimeLightgunTest")
    except OSError:
        pass


def test_enable_disable_roundtrip(key):
    assert autostart.is_enabled(key_path=key) is False
    autostart.enable('"C:\\x\\pythonw.exe" "C:\\x\\run_gaime.pyw"', key_path=key)
    assert autostart.is_enabled(key_path=key) is True
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
        assert winreg.QueryValueEx(k, autostart.VALUE_NAME)[0] == '"C:\\x\\pythonw.exe" "C:\\x\\run_gaime.pyw"'
    autostart.disable(key_path=key)
    assert autostart.is_enabled(key_path=key) is False


def test_disable_when_not_enabled_is_noop(key):
    autostart.disable(key_path=key)
    assert autostart.is_enabled(key_path=key) is False


class FakeTask:
    def __init__(self, exists=False, ok=True):
        self.exists, self.ok, self.calls = exists, ok, []

    def task_exists(self):
        return self.exists

    def create_task(self, elevated, run_elevated=None):
        self.calls.append(("create", elevated))
        self.exists = self.exists or self.ok
        return self.ok

    def delete_task(self, elevated, run_elevated=None):
        self.calls.append(("delete", elevated))
        self.exists = self.exists and not self.ok
        return self.ok


def test_apply_uses_the_run_key_normally_and_a_task_as_administrator(key):
    task = FakeTask()
    assert autostart.apply(True, False, "cmd", False, task=task, key_path=key)
    assert autostart.is_enabled(key_path=key) and task.calls == []
    assert autostart.apply(True, True, "cmd", True, task=task, key_path=key)
    assert task.exists and not autostart.is_enabled(key_path=key)  # no Run entry: it would ask UAC at logon
    assert autostart.is_on(task=task, key_path=key)
    assert autostart.apply(True, False, "cmd", True, task=task, key_path=key)
    assert not task.exists and autostart.is_enabled(key_path=key)
    assert autostart.apply(False, False, "cmd", True, task=task, key_path=key)
    assert not autostart.is_on(task=task, key_path=key)


def test_apply_reports_a_declined_uac(key):
    assert not autostart.apply(True, True, "cmd", False, task=FakeTask(ok=False), key_path=key)
    assert not autostart.apply(False, False, "cmd", False, task=FakeTask(exists=True, ok=False), key_path=key)
