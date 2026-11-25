import subprocess

import pytest

from gaime.hidhide import HidHide, HidHideError

ID = r"HID\VID_2E2C&PID_0631&MI_01\7&2B5076F7&0&0000"


def fake_run(stdout="", returncode=0, calls=None):
    def run(argv, **kwargs):
        if calls is not None:
            calls.append(list(argv))
        return subprocess.CompletedProcess(argv, returncode, stdout=stdout, stderr="")
    return run


def test_hidden_parses_dev_list():
    out = f'--dev-hide "{ID}"\n'
    hh = HidHide("cli.exe", run=fake_run(stdout=out))
    assert hh.hidden() == [ID]


def test_hide_skips_when_already_hidden():
    calls = []
    hh = HidHide("cli.exe", run=fake_run(stdout=f'--dev-hide "{ID}"\n', calls=calls))
    hh.hide(ID)
    assert not any("--dev-hide" in c for c in calls)


def test_hide_issues_dev_hide_for_new_id():
    calls = []
    hh = HidHide("cli.exe", run=fake_run(stdout="", calls=calls))
    hh.hide(ID)
    assert ["cli.exe", "--dev-hide", ID] in calls


def test_nonzero_exit_raises():
    hh = HidHide("cli.exe", run=fake_run(returncode=1))
    with pytest.raises(HidHideError):
        hh.cloak_on()


def test_is_installed_false_when_cli_missing(tmp_path):
    assert HidHide(str(tmp_path / "missing.exe")).is_installed() is False
