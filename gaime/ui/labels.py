from gaime.config import Action

CHOICES: list[tuple[str, Action]] = [
    ("Brak", Action("none")),
    ("Mysz: lewy", Action("mouse", "left")),
    ("Mysz: prawy", Action("mouse", "right")),
    ("Mysz: środkowy", Action("mouse", "middle")),
    ("Strzał poza ekran", Action("offscreen")),
]
KEY_CHOICE = "Klawisz…"
INPUT_LABELS = {"TRIGGER": "Spust", "A": "A", "B": "B", "COIN": "Moneta", "PAUSE": "Pauza"}

_NAMED = {0x08: "Backspace", 0x09: "Tab", 0x0D: "Enter", 0x10: "Shift", 0x11: "Ctrl", 0x12: "Alt",
          0x1B: "Esc", 0x20: "Spacja", 0x21: "PgUp", 0x22: "PgDn", 0x23: "End", 0x24: "Home",
          0x25: "←", 0x26: "↑", 0x27: "→", 0x28: "↓", 0x2D: "Insert", 0x2E: "Delete"}


def key_name(vk: int) -> str:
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
        return f"Klawisz: {key_name(int(a.value, 16))}"
    for label, choice in CHOICES:
        if choice == a:
            return label
    return "Brak"
