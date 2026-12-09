from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication

from gaime.dependencies import MISSING, OK, PARTIAL, RESTART, UNKNOWN, check


class FakeEngine:
    def __init__(self, guns: dict[int, str | None]):  # slot -> button driver of a connected gun
        self.config = SimpleNamespace(slots=[SimpleNamespace(port_id=f"P{i}" if i in guns else None) for i in range(2)])
        self._guns = guns
        self.hidhide = SimpleNamespace(is_installed=lambda: True)

    def slot_state(self, slot):
        return "active" if slot in self._guns else "unassigned"

    def key_driver(self, port):
        return self._guns[int(port[1:])]


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def by_key(deps):
    return {d.key: d for d in deps}


def test_all_installed():
    deps = by_key(check(FakeEngine({0: "WinUSB"}), vigem_state=lambda: OK, vjoy_devices=lambda: [1, 2]))
    assert [d.key for d in check(FakeEngine({}), vigem_state=lambda: OK, vjoy_devices=lambda: [])] == \
        ["hidhide", "winusb", "vjoy", "vigem"]
    assert deps["hidhide"].state == OK and deps["hidhide"].need == "required"
    assert deps["winusb"].need == "recommended"
    assert deps["vigem"].state == OK and deps["vigem"].need == "optional"
    assert deps["vjoy"].state == OK and deps["vjoy"].info == (1, 2)
    assert deps["winusb"].state == OK and deps["winusb"].info == ((0, "WinUSB"),)


def test_missing_and_partial():
    deps = by_key(check(FakeEngine({0: "WinUSB", 1: "HidUsb"}), hidhide_installed=lambda: False,
                        vigem_state=lambda: RESTART, vjoy_devices=lambda: None))
    assert deps["hidhide"].state == MISSING
    assert deps["vigem"].state == RESTART
    assert deps["vjoy"].state == MISSING and deps["vjoy"].info == ()
    assert deps["winusb"].state == PARTIAL


def test_winusb_needs_a_connected_gun():
    deps = by_key(check(FakeEngine({}), vigem_state=lambda: MISSING, vjoy_devices=lambda: None))
    assert deps["winusb"].state == UNKNOWN
    assert by_key(check(FakeEngine({1: None}), vigem_state=lambda: OK, vjoy_devices=lambda: None))["winusb"].state == MISSING


def test_dependencies_dialog_lists_every_program(app):
    from gaime.ui.dependencies_dialog import DependenciesDialog
    eng = FakeEngine({0: "HidUsb"})
    dlg = DependenciesDialog(eng, checker=lambda e: check(e, vigem_state=lambda: MISSING, vjoy_devices=lambda: [1]))
    assert set(dlg.names) == {"hidhide", "vigem", "vjoy", "winusb"}
    assert "wymagany" in dlg.names["hidhide"].text() and "opcjonalny" in dlg.names["vjoy"].text()
    assert "zalecany" in dlg.names["winusb"].text()
    assert dlg.names["winusb"].text().startswith("Sterownik <b>WinUSB</b> (instalowany programem <b>Zadig</b>)")
    assert "nie zainstalowany" in dlg.states["vigem"].text()
    assert "urządzenia: 1" in dlg.states["vjoy"].text()
    assert "Pistolet 1: HidUsb" in dlg.states["winusb"].text()
    assert "href='https://github.com/nefarius/HidHide/releases'" in dlg.whats["hidhide"].text()
    assert "href='https://zadig.akeo.ie/'" in dlg.whats["winusb"].text()
    assert "href='https://github.com/jshafer817/vJoy/releases'" in dlg.whats["vjoy"].text()
    assert "href='https://github.com/nefarius/ViGEmBus/releases'" in dlg.whats["vigem"].text()
    assert all(w.openExternalLinks() for w in dlg.whats.values())
