"""Profile files: a gun tab's game settings saved to a JSON file and loaded back (e.g. one file per game).

A file holds the button mapping panel (mapping, turbo, offscreen timings), the output kind (mouse cursor, vJoy or
Xbox pad, not the device number: loading keeps the tab's own device where it can) and the aiming options (pad
stick, velocity aiming, gestures, smoothing, relative mouse). Calibration, monitor and the chosen gun stay with the
tab: they belong to the machine, not to the game.
"""
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

from gaime.config import (VJOY_MAX_DEVICES, X360_MAX_PADS, Config, Profile, _profile_from, is_vjoy, is_x360,
                          valid_relative_scale)

FORMAT = 1
KINDS = ("cursor", "vjoy", "x360")
FIELDS = ("mapping", "offscreen_hold_ms", "offscreen_settle_ms", "turbo", "turbo_hz", "smoothing", "smoothing_strength",
          "pad_stick", "pad_velocity", "pad_velocity_scale", "pad_deadzone", "pad_gestures", "pad_gesture_pct")


class ProfileFileError(Exception):
    pass


def default_dir() -> Path:
    return Path(os.environ.get("APPDATA", Path.home())) / "GaimeLightgun" / "profiles"


def output_kind(output: str) -> str:
    return "vjoy" if is_vjoy(output) else "x360" if is_x360(output) else "cursor"


def export(p: Profile, cfg: Config) -> dict:
    d = asdict(p)
    return {"gaime_profile": FORMAT, "output": output_kind(p.output), **{k: d[k] for k in FIELDS},
            "cursor_relative": cfg.cursor_relative, "relative_scale": cfg.relative_scale}


def write(path: Path, data: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


@dataclass
class LoadedProfile:
    kind: str
    raw: dict  # the file's fields; validated against the output they are applied to (resolve())
    cursor_relative: bool
    relative_scale: float


def read(path: Path) -> LoadedProfile:
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise ProfileFileError(str(e)) from e
    if not isinstance(d, dict) or d.get("gaime_profile") != FORMAT:
        raise ProfileFileError("not a GAIME profile file")
    kind = d.get("output") if d.get("output") in KINDS else "cursor"
    return LoadedProfile(kind, {k: d[k] for k in FIELDS if k in d}, d.get("cursor_relative") is True,
                         valid_relative_scale(d.get("relative_scale", 1.0)))


def pick_output(kind: str, slot: int, slots: list[Profile], pads_available: bool) -> str | None:
    """The output this tab gets for a profile of `kind`: its own device if it already has one of that kind, else
    the first one no other tab uses. None: an Xbox pad without ViGEmBus (the tab keeps its output)."""
    current = slots[slot].output
    if kind == "cursor":
        return "cursor"
    if output_kind(current) == kind:
        return current
    if kind == "x360" and not pads_available:
        return None
    count = X360_MAX_PADS if kind == "x360" else VJOY_MAX_DEVICES
    used = {s.output for i, s in enumerate(slots) if i != slot}
    return next((f"{kind}:{n}" for n in range(1, count + 1) if f"{kind}:{n}" not in used), f"{kind}:1")


def resolve(loaded: LoadedProfile, output: str, slot: int) -> tuple[dict, int]:
    """The profile fields validated for `output`, and how many button actions that output cannot do (dropped)."""
    p = _profile_from({**loaded.raw, "output": output}, slot)
    wanted = sum(1 for v in (loaded.raw.get("mapping") or {}).values() if isinstance(v, dict) and v.get("kind") != "none")
    kept = sum(1 for a in p.mapping.values() if a.kind != "none")
    fields = {k: getattr(p, k) for k in FIELDS}
    fields["turbo"] = [n for n in fields["turbo"] if n in p.mapping]
    return fields, max(wanted - kept, 0)
