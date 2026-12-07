from gaime.config import PAD_BUTTONS, Action, is_vjoy, is_x360
from gaime.constants import INPUTS
from gaime.i18n import STRINGS, t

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


def CHOICES(output: str = "cursor") -> list[tuple[str, Action]]:  # noqa: N802 - kept name, language-aware
    joystick = is_vjoy(output) or is_x360(output)  # no offscreen shot: a reload is just a bound button there
    out = [(t(k), a) for k, a in _CHOICE_KEYS if not (joystick and a.kind == "offscreen")]
    if is_vjoy(output):
        out += [(t("act.joy", n=n), Action("joy", str(n))) for n in range(1, len(INPUTS) + 1)]  # one per gun button
    if is_x360(output):
        out += [(t("act.pad", name=pad_name(b)), Action("pad", b)) for b in PAD_BUTTONS]
    return out


def pad_name(button: str) -> str:
    """'A', 'Start', 'LT (lewy spust)', 'krzyżak ↑' ..."""
    key = f"pad.{button}"
    return t(key) if key in STRINGS else button


def port_label(port_id: str, state: str) -> str:
    """'Port USB 3 — aktywny': the port number is the last '&' field of the composite device ID."""
    number = port_id.rsplit("&", 1)[-1]
    key = f"state.{state}"
    return t("gun.port", n=number, state=t(key) if key in STRINGS else state)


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
    if a.kind == "joy":
        return t("act.joy", n=a.value)
    if a.kind == "pad":
        return t("act.pad", name=pad_name(a.value))
    for label, choice in CHOICES():
        if choice == a:
            return label
    return t("act.none")
