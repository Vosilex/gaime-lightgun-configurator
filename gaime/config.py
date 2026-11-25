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
    kind: Literal["none", "mouse", "key", "offscreen", "pause"]
    value: str = ""


def _default_mapping() -> dict[str, Action]:
    m = {name: Action("none") for name in INPUTS}
    m["TRIGGER"] = Action("mouse", "left")
    return m


@dataclass
class Profile:
    port_id: str
    name: str = "Pistolet 1"
    calibration: list[list[float]] | None = None
    monitor: Monitor | None = None
    mapping: dict[str, Action] = field(default_factory=_default_mapping)
    offscreen_hold_ms: int = 50
    offscreen_settle_ms: int = 30


@dataclass
class Config:
    profiles: dict[str, Profile]
    autostart: bool = False
    language: str = "pl"
    notifications: bool = True
    pause_hotkey: list[int] = field(default_factory=lambda: list(DEFAULT_HOTKEY))  # [modifiers, vk]


def default_path() -> Path:
    return Path(os.environ.get("APPDATA", Path.home())) / "GaimeLightgun" / "config.json"


_MOUSE_BUTTONS = ("left", "right", "middle")


def _valid_action(v) -> Action | None:
    if not isinstance(v, dict):
        return None
    kind, value = v.get("kind"), str(v.get("value", ""))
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


def _profile_from(d: dict) -> Profile:
    mapping = _default_mapping()
    for k, v in (d.get("mapping") or {}).items():
        if k in mapping:
            mapping[k] = _valid_action(v) or Action("none")
    mon = d.get("monitor")
    return Profile(
        port_id=d["port_id"],
        name=d.get("name", "Pistolet 1"),
        calibration=_valid_calibration(d.get("calibration")),
        monitor=Monitor(**mon) if mon else None,
        mapping=mapping,
        offscreen_hold_ms=int(d.get("offscreen_hold_ms", 50)),
        offscreen_settle_ms=int(d.get("offscreen_settle_ms", 30)),
    )


def load(path: Path) -> Config:
    if not path.exists():
        return Config(profiles={})
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return Config(profiles={})
    try:
        d = json.loads(text)
        profiles = {p["port_id"]: _profile_from(p) for p in d.get("profiles", [])}
        lang = d.get("language", "pl")
        return Config(profiles=profiles, autostart=bool(d.get("autostart", False)),
                      language=lang if lang in LANGUAGES else "pl",
                      notifications=bool(d.get("notifications", True)),
                      pause_hotkey=_valid_hotkey_value(d.get("pause_hotkey")))
    except (ValueError, KeyError, TypeError, AttributeError):
        os.replace(path, path.with_name(path.name + ".bad"))
        return Config(profiles={})


def save(cfg: Config, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"autostart": cfg.autostart, "language": cfg.language, "notifications": cfg.notifications,
            "pause_hotkey": list(cfg.pause_hotkey),
            "profiles": [asdict(p) for p in cfg.profiles.values()]}
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
