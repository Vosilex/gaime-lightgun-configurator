from gaime.config import Action
from gaime.i18n import t

_CHOICE_KEYS: list[tuple[str, Action]] = [
    ("act.none", Action("none")),
    ("act.mouse.left", Action("mouse", "left")),
    ("act.mouse.right", Action("mouse", "right")),
    ("act.mouse.middle", Action("mouse", "middle")),
    ("act.offscreen", Action("offscreen")),
    ("act.pause", Action("pause")),
]

_NAMED = {0x08: "Backspace", 0x09: "Tab", 0x0D: "Enter", 0x10: "Shift", 0x11: "Ctrl", 0x12: "Alt",
          0x1B: "Esc", 0x21: "PgUp", 0x22: "PgDn", 0x23: "End", 0x24: "Home",
          0x25: "←", 0x26: "↑", 0x27: "→", 0x28: "↓", 0x2D: "Insert", 0x2E: "Delete"}


def CHOICES() -> list[tuple[str, Action]]:  # noqa: N802 - kept name, now language-aware
    return [(t(k), a) for k, a in _CHOICE_KEYS]


def key_choice() -> str:
    return t("act.key_choice")


def input_label(name: str) -> str:
    return t(f"in.{name}")


def key_name(vk: int) -> str:
    if vk == 0x20:
        return t("key.space")
    if vk in _NAMED:
        return _NAMED[vk]
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return chr(vk)
    if 0x70 <= vk <= 0x87:
        return f"F{vk - 0x6F}"
    if 0x60 <= vk <= 0x69:
        return f"Num {vk - 0x60}"
    return f"VK 0x{vk:02X}"


def action_label(a: Action) -> str:
    if a.kind == "key":
        return t("act.key", name=key_name(int(a.value, 16)))
    for label, choice in CHOICES():
        if choice == a:
            return label
    return t("act.none")
