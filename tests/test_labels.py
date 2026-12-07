from gaime.config import Action
from gaime.ui.labels import CHOICES, action_label, key_name


def test_choices_cover_all_action_kinds():
    kinds = {a.kind for _, a in CHOICES()}
    assert kinds == {"none", "mouse", "offscreen", "pause"}  # "key" is chosen via capture


def test_action_label():
    assert action_label(Action("none")) == "Brak"
    assert action_label(Action("mouse", "left")) == "Mysz: lewy"
    assert action_label(Action("offscreen")) == "Strzał poza ekran"
    assert action_label(Action("key", "0x1B")) == "Klawisz: Esc"


def test_key_name_fallback():
    assert key_name(0x41) == "A"
    assert key_name(0x70) == "F1"
    assert key_name(0xE9) == "VK 0xE9"


def test_port_label():
    from gaime.ui.labels import port_label
    assert port_label(r"USB\VID_2E2C&PID_0631&376ABA2D&0&3", "active") == "Port USB 3 — aktywny"


def test_joystick_choices_only_for_vjoy_outputs():
    from gaime.config import Action
    joy = [a.value for _, a in CHOICES("vjoy:1") if a.kind == "joy"]
    assert joy == ["1", "2", "3", "4", "5"]  # one joystick button per gun button
    assert ("Joystick: przycisk 6", Action("joy", "6")) not in CHOICES("vjoy:2")  # 6 is reserved for the offscreen reload
    assert not any(a.kind == "joy" for _, a in CHOICES("cursor"))


def test_pad_choices_only_for_xbox_pad_outputs():
    pads = [(label, a.value) for label, a in CHOICES("x360:1") if a.kind == "pad"]
    assert [v for _, v in pads] == ["A", "B", "X", "Y", "LB", "RB", "LT", "RT", "BACK", "START", "LS", "RS",
                                    "UP", "DOWN", "LEFT", "RIGHT"]
    assert ("Pad: A", "A") in pads and ("Pad: krzyżak ↑", "UP") in pads and ("Pad: LT (lewy spust)", "LT") in pads
    assert not any(a.kind == "pad" for _, a in CHOICES("cursor")) and not any(a.kind == "pad" for _, a in CHOICES("vjoy:1"))
    assert not any(a.kind == "joy" for _, a in CHOICES("x360:1"))
    assert action_label(Action("pad", "LS")) == "Pad: LS (wciśnięcie lewej gałki)"
    assert action_label(Action("pad", "START")) == "Pad: Start"


def test_offscreen_shot_only_for_the_cursor():
    for output, offered in (("cursor", True), ("vjoy:1", False), ("x360:1", False)):
        assert any(a.kind == "offscreen" for _, a in CHOICES(output)) == offered
