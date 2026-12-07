import xml.etree.ElementTree as ET

from gaime import elevation


def test_should_elevate_only_when_asked_not_elevated_and_not_tried_already():
    assert elevation.should_elevate(True, False, ["gaime"])
    assert not elevation.should_elevate(False, False, ["gaime"])
    assert not elevation.should_elevate(True, True, ["gaime"])
    assert not elevation.should_elevate(True, False, ["gaime", elevation.NO_ELEVATE_ARG])  # UAC declined: no loop


def test_relaunch_passes_the_program_and_marks_the_restart(monkeypatch):
    monkeypatch.setattr(elevation, "launch_parts", lambda: (r"C:\x\GaimeLightgun.exe", []))
    monkeypatch.setattr(elevation.sys, "argv", ["gaime", "--foo", elevation.RESTARTED_ARG])
    started = []
    ok = elevation.relaunch_elevated([elevation.RESTARTED_ARG, elevation.NO_ELEVATE_ARG],
                                     runas=lambda exe, args: started.append((exe, args)) or True)
    assert ok and started == [(r"C:\x\GaimeLightgun.exe", ["--foo", elevation.RESTARTED_ARG, elevation.NO_ELEVATE_ARG])]
    assert not elevation.relaunch_elevated([], runas=lambda exe, args: False)


def test_task_xml_runs_at_this_users_logon_with_the_highest_rights_and_no_time_limit():
    xml = elevation.task_xml(r"C:\Program Files\G & L\GaimeLightgun.exe", [r"C:\a b\run.pyw"], r"PC\Will")
    ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
    root = ET.fromstring(xml.split("\n", 1)[1])
    assert root.find("t:Triggers/t:LogonTrigger/t:UserId", ns).text == r"PC\Will"
    assert root.find("t:Principals/t:Principal/t:RunLevel", ns).text == "HighestAvailable"
    assert root.find("t:Settings/t:ExecutionTimeLimit", ns).text == "PT0S"  # never stopped after 72 h
    assert root.find("t:Settings/t:DisallowStartIfOnBatteries", ns).text == "false"
    assert root.find("t:Actions/t:Exec/t:Command", ns).text == r"C:\Program Files\G & L\GaimeLightgun.exe"
    assert root.find("t:Actions/t:Exec/t:Arguments", ns).text == r'"C:\a b\run.pyw"'


def test_schtasks_goes_through_uac_when_not_elevated():
    calls = []
    assert elevation._schtasks(["/Delete", "/TN", "X", "/F"], False,
                               run_elevated=lambda exe, args: calls.append((exe, args)) or True)
    assert calls == [("schtasks.exe", "/Delete /TN X /F")]
