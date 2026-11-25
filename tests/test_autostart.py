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
