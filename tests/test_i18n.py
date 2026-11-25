import pytest

from gaime import i18n
from gaime.config import Action, Config, load, save
from gaime.ui.labels import CHOICES, action_label, key_name


@pytest.fixture(autouse=True)
def _restore_language():
    yield
    i18n.set_language("pl")


def test_every_string_has_all_languages():
    for key, texts in i18n.STRINGS.items():
        assert set(texts) == set(i18n.LANGUAGES), key


def test_t_switches_language_and_formats():
    i18n.set_language("pl")
    assert i18n.t("cal.target", n=1, total=9).startswith("Wyceluj")
    i18n.set_language("en")
    assert i18n.t("cal.target", n=1, total=9) == "Aim at the centre of the target and pull the trigger (1/9)"


def test_unknown_language_falls_back_to_polish():
    i18n.set_language("de")
    assert i18n.current() == "pl"


def test_labels_follow_language():
    i18n.set_language("en")
    assert action_label(Action("mouse", "left")) == "Mouse: left"
    assert key_name(0x20) == "Space"
    assert [c for c, _ in CHOICES()][0] == "None"
    i18n.set_language("pl")
    assert action_label(Action("mouse", "left")) == "Mysz: lewy"


def test_config_language_roundtrip_and_validation(tmp_path):
    p = tmp_path / "config.json"
    save(Config(profiles={}, language="en"), p)
    assert load(p).language == "en"
    p.write_text('{"profiles": [], "language": "xx"}')
    assert load(p).language == "pl"
