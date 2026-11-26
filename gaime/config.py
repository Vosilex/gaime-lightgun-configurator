import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

from gaime.constants import INPUTS
from gaime.geometry import Monitor
from gaime.hotkey import DEFAULT_HOTKEY, valid_hotkey
from gaime.i18n import LANGUAGES


@dataclass
class Action:
    kind: Literal["none", "mouse", "key", "offscreen", "pause", "joy"]
    value: str = ""


SLOT_COUNT = 2
JOY_BUTTONS = 8
VJOY_MAX_DEVICES = 16


def is_vjoy(output: str) -> bool:
    return output.startswith("vjoy:")


def vjoy_device(output: str) -> int | None:
    n = output[5:] if is_vjoy(output) else ""
    return int(n) if n.isdigit() and 1 <= int(n) <= VJOY_MAX_DEVICES else None


def valid_output(output) -> bool:
    return isinstance(output, str) and (output == "cursor" or vjoy_device(output) is not None)


def all_outputs() -> list[str]:
    return ["cursor"] + [f"vjoy:{n}" for n in range(1, VJOY_MAX_DEVICES + 1)]


def default_output(slot: int) -> str:
    return "cursor" if slot == 0 else f"vjoy:{slot}"


def default_mapping(output: str = "cursor") -> dict[str, Action]:
    if is_vjoy(output):
        return {name: Action("joy", str(i + 1)) for i, name in enumerate(INPUTS)}
    m = {name: Action("none") for name in INPUTS}
    m["TRIGGER"] = Action("mouse", "left")
    return m


@dataclass
class Profile:
    """Settings of one gun tab (slot). `port_id` is the physical gun assigned to it, or None."""
    port_id: str | None = None
    name: str = "Pistolet 1"
    calibration: list[list[float]] | None = None
    monitor: Monitor | None = None
    mapping: dict[str, Action] = field(default_factory=default_mapping)
    offscreen_hold_ms: int = 50
    offscreen_settle_ms: int = 30
    output: str = "cursor"  # "cursor" or "vjoy:N"

    @classmethod
    def for_slot(cls, slot: int, **kw) -> "Profile":
        kw.setdefault("name", f"Pistolet {slot + 1}")
        kw.setdefault("output", default_output(slot))
        kw.setdefault("mapping", default_mapping(kw["output"]))
        return cls(**kw)


def _default_slots() -> list[Profile]:
    return [Profile.for_slot(i) for i in range(SLOT_COUNT)]


@dataclass
class Config:
    slots: list[Profile] = field(default_factory=_default_slots)
    autostart: bool = False
    language: str = "pl"
    notifications: bool = True
    last_tab: int = 0  # settings window tab shown last
    pause_hotkey: list[int] = field(default_factory=lambda: list(DEFAULT_HOTKEY))  # [modifiers, vk]

    def slot_for_port(self, port: str) -> int | None:
        return next((i for i, s in enumerate(self.slots) if s.port_id == port), None)


def default_path() -> Path:
    return Path(os.environ.get("APPDATA", Path.home())) / "GaimeLightgun" / "config.json"


_MOUSE_BUTTONS = ("left", "right", "middle")


def _valid_action(v, output: str = "cursor") -> Action | None:
    if not isinstance(v, dict):
        return None
    kind, value = v.get("kind"), str(v.get("value", ""))
    if kind == "joy":
        return Action("joy", value) if is_vjoy(output) and value.isdigit() and 1 <= int(value) <= JOY_BUTTONS             else None
    if kind in ("none", "offscreen", "pause"):
        return Action(kind)
    if kind == "mouse" and value in _MOUSE_BUTTONS:
        return Action(kind, value)
    if kind == "key":
        try:
            if 0 < int(value, 16) < 256:
                return Action(kind, value)
        except ValueError:
            pass
    return None


def _valid_calibration(c) -> list[list[float]] | None:
    try:
        rows = [[float(v) for v in row] for row in c]
    except (TypeError, ValueError):
        return None
    return rows if len(rows) == 3 and all(len(r) == 3 for r in rows) else None


def _valid_hotkey_value(v) -> list[int]:
    try:
        mods, vk = int(v[0]), int(v[1])
    except (TypeError, ValueError, IndexError):
        return list(DEFAULT_HOTKEY)
    return [mods, vk] if valid_hotkey(mods, vk) else list(DEFAULT_HOTKEY)


def _profile_from(d: dict, slot: int) -> Profile:
    output = d.get("output") if valid_output(d.get("output")) else default_output(slot)
    mapping = default_mapping(output)
    for k, v in (d.get("mapping") or {}).items():
        if k in mapping:
            mapping[k] = _valid_action(v, output) or Action("none")
    mon = d.get("monitor")
    port = d.get("port_id")
    return Profile(
        port_id=str(port) if port else None,
        name=d.get("name", f"Pistolet {slot + 1}"),
        calibration=_valid_calibration(d.get("calibration")),
        monitor=Monitor(**mon) if mon else None,
        mapping=mapping,
        offscreen_hold_ms=int(d.get("offscreen_hold_ms", 50)),
        offscreen_settle_ms=int(d.get("offscreen_settle_ms", 30)),
        output=output,
    )


def mapping_for_output(mapping: dict, old: str, new: str) -> dict:
    """Default mapping follows the output; a customised one is kept (joystick buttons dropped for the cursor)."""
    if mapping == default_mapping(old):
        return default_mapping(new)
    if is_vjoy(new):
        return dict(mapping)
    return {k: (Action("none") if a.kind == "joy" else a) for k, a in mapping.items()}


def _dedupe_outputs(slots: list[Profile]) -> None:
    """Each output belongs to one slot: a later duplicate gets the first free output (mapping follows it)."""
    used: set[str] = set()
    for s in slots:
        if s.output in used:
            new = next(o for o in all_outputs() if o not in used and o not in {x.output for x in slots})
            s.mapping = mapping_for_output(s.mapping, s.output, new)
            s.output = new
        used.add(s.output)


def _migrated_profile(profiles: list) -> list:
    """Old per-port format -> slot 0: the (last) calibrated profile, else the most recent one."""
    calibrated = [p for p in profiles if isinstance(p, dict) and p.get("calibration")]
    pick = calibrated[-1:] or profiles[-1:]
    return list(pick)


def load(path: Path) -> Config:
    if not path.exists():
        return Config()
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return Config()
    try:
        d = json.loads(text)
        raw = d["slots"] if "slots" in d else _migrated_profile(d.get("profiles", []))
        slots = [_profile_from(raw[i], i) if i < len(raw) else Profile.for_slot(i) for i in range(SLOT_COUNT)]
        _dedupe_outputs(slots)
        lang = d.get("language", "pl")
        return Config(slots=slots, autostart=bool(d.get("autostart", False)),
                      language=lang if lang in LANGUAGES else "pl",
                      notifications=bool(d.get("notifications", True)),
                      last_tab=d["last_tab"] if isinstance(d.get("last_tab"), int) else 0,
                      pause_hotkey=_valid_hotkey_value(d.get("pause_hotkey")))
    except (ValueError, KeyError, TypeError, AttributeError):
        os.replace(path, path.with_name(path.name + ".bad"))
        return Config()


def save(cfg: Config, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"autostart": cfg.autostart, "language": cfg.language, "notifications": cfg.notifications,
            "last_tab": cfg.last_tab,
            "pause_hotkey": list(cfg.pause_hotkey),
            "slots": [asdict(p) for p in cfg.slots]}
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
