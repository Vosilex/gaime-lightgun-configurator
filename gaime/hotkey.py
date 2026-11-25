"""The global pause/resume shortcut: Windows RegisterHotKey modifier flags + virtual-key code."""

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN = 0x0001, 0x0002, 0x0004, 0x0008
MOD_MASK = MOD_ALT | MOD_CONTROL | MOD_SHIFT | MOD_WIN
DEFAULT_HOTKEY = (MOD_CONTROL | MOD_SHIFT, 0x51)  # Ctrl+Shift+Q
_MODIFIER_VKS = {0x10, 0x11, 0x12, 0x5B, 0x5C, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5}


def valid_hotkey(mods: int, vk: int) -> bool:
    """At least one modifier (so normal typing is never hijacked) plus one non-modifier key."""
    return bool(mods & MOD_MASK) and 0 < vk < 256 and vk not in _MODIFIER_VKS


def hotkey_text(mods: int, vk: int) -> str:
    from gaime.ui.labels import key_name  # lazy: labels imports config, which imports this module
    parts = [name for flag, name in ((MOD_CONTROL, "Ctrl"), (MOD_ALT, "Alt"), (MOD_SHIFT, "Shift"),
                                     (MOD_WIN, "Win")) if mods & flag]
    return "+".join(parts + [key_name(vk)])


def win_mods_from_qt(qt_mods) -> int:
    """Qt keyboard modifiers -> RegisterHotKey MOD_* flags."""
    from PySide6.QtCore import Qt
    out = 0
    for qt_flag, win_flag in ((Qt.ControlModifier, MOD_CONTROL), (Qt.AltModifier, MOD_ALT),
                              (Qt.ShiftModifier, MOD_SHIFT), (Qt.MetaModifier, MOD_WIN)):
        if qt_mods & qt_flag:
            out |= win_flag
    return out
