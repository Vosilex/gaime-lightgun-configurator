from gaime import i18n
from gaime.config import Config, load, save
from gaime.hotkey import DEFAULT_HOTKEY, MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, hotkey_text, valid_hotkey


def test_default_is_ctrl_shift_q():
    assert DEFAULT_HOTKEY == (MOD_CONTROL | MOD_SHIFT, 0x51)
    assert hotkey_text(*DEFAULT_HOTKEY) == "Ctrl+Shift+Q"


def test_hotkey_text_orders_modifiers_and_names_keys():
    assert hotkey_text(MOD_ALT | MOD_WIN | MOD_CONTROL, 0x70) == "Ctrl+Alt+Win+F1"
    i18n.set_language("en")
    try:
        assert hotkey_text(MOD_SHIFT, 0x20) == "Shift+Space"
    finally:
        i18n.set_language("pl")


def test_valid_hotkey_needs_a_modifier_and_a_real_key():
    assert valid_hotkey(MOD_CONTROL, 0x50)
    assert not valid_hotkey(0, 0x50)  # a plain key would hijack normal typing
    assert not valid_hotkey(MOD_CONTROL, 0x11)  # a modifier on its own is not a key
    assert not valid_hotkey(MOD_CONTROL, 0)


def test_config_roundtrip_and_fallback(tmp_path):
    path = tmp_path / "config.json"
    assert Config(profiles={}).pause_hotkey == list(DEFAULT_HOTKEY)
    save(Config(profiles={}, pause_hotkey=[MOD_ALT, 0x50]), path)
    assert load(path).pause_hotkey == [MOD_ALT, 0x50]
    path.write_text('{"profiles": [], "pause_hotkey": [0, 80]}')
    assert load(path).pause_hotkey == list(DEFAULT_HOTKEY)


def test_qt_modifiers_map_to_windows_flags():
    from PySide6.QtCore import Qt
    from gaime.hotkey import win_mods_from_qt
    assert win_mods_from_qt(Qt.ControlModifier | Qt.ShiftModifier) == MOD_CONTROL | MOD_SHIFT
    assert win_mods_from_qt(Qt.AltModifier | Qt.MetaModifier) == MOD_ALT | MOD_WIN
    assert win_mods_from_qt(Qt.NoModifier) == 0


def test_version_and_links():
    import gaime
    assert gaime.__version__ == "1.0.0"
    assert gaime.GITHUB_URL == "https://github.com/Vosilex/gaime-lightgun"
