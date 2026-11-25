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
