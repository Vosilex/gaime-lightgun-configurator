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


def test_unknown_language_falls_back_to_english():
    i18n.set_language("de")
    assert i18n.current() == "en"
    i18n.set_language(None)
    assert i18n.current() == "en"


def test_labels_follow_language():
    i18n.set_language("en")
    assert action_label(Action("mouse", "left")) == "Mouse: left"
    assert key_name(0x20) == "Space"
    assert [c for c, _ in CHOICES()][0] == "None"
    i18n.set_language("pl")
    assert action_label(Action("mouse", "left")) == "Mysz: lewy"


def test_config_language_roundtrip_and_validation(tmp_path):
    p = tmp_path / "config.json"
    save(Config(language="en"), p)
    assert load(p).language == "en"
    p.write_text('{"slots": [], "language": "xx"}')
    assert load(p).language is None  # unknown: follow Windows again
    save(Config(), p)
    assert load(p).language is None  # never chosen: stays unset


def test_system_language_is_used_when_available_else_english():
    assert i18n.system_language(0x0415) == "pl"  # Polish (Poland)
    assert i18n.system_language(0x0409) == "en"  # English (US)
    assert i18n.system_language(0x0809) == "en"  # English (UK)
    assert i18n.system_language(0x0407) == "en"  # German: not available, English
    assert i18n.system_language(0xFFFF) == "en"  # unknown id


def test_language_list_is_alphabetical_by_own_name():
    order = i18n.languages_sorted()
    names = [i18n.LANGUAGE_NAMES[c] for c in order]
    assert names == sorted(names, key=str.casefold) and order == ["en", "pl"]


def test_language_names_do_not_depend_on_the_ui_language():
    i18n.set_language("en")
    en = dict(i18n.LANGUAGE_NAMES)
    i18n.set_language("pl")
    assert i18n.LANGUAGE_NAMES == en == {"pl": "Polski", "en": "English"}


def test_serial_fix_failure_points_to_the_button_not_a_script():
    # the release folder has no tools\ scripts, so the message must not send users there
    for lang, button in (("pl", "Napraw"), ("en", "Fix")):
        text = i18n.STRINGS["serial.fix_failed"][lang]
        assert "tools" not in text and ".ps1" not in text and button in text
