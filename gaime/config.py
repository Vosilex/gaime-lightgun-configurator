import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

from gaime.constants import INPUTS
from gaime.geometry import Monitor, same_screen
from gaime.hotkey import DEFAULT_HOTKEY, valid_hotkey
from gaime.i18n import LANGUAGES
from gaime.pad_gesture import (THRESHOLD_DEFAULT, THRESHOLD_MAX, THRESHOLD_MIN, WINDOW_DEFAULT_MS, WINDOW_MAX_MS,
                               WINDOW_MIN_MS)
from gaime.pad_velocity import DEADZONE_DEFAULT, DEADZONE_MAX, SCALE_DEFAULT, SCALE_MAX, SCALE_MIN


@dataclass
class Action:
    kind: Literal["none", "mouse", "key", "offscreen", "pause", "joy", "pad"]
    value: str = ""


SLOT_COUNT = 2
JOY_BUTTONS = 5  # one per gun button; 6-9 are the gestures' buttons (gaime.output_vjoy.GESTURE_BUTTONS)
VJOY_MAX_DEVICES = 16
X360_MAX_PADS = 4  # XInput serves at most 4 pads
# Xbox 360 pad buttons a gun button can be mapped to
PAD_BUTTONS = ("A", "B", "X", "Y", "LB", "RB", "LT", "RT", "BACK", "START", "LS", "RS", "UP", "DOWN", "LEFT", "RIGHT")
RELATIVE_SCALE_MIN, RELATIVE_SCALE_MAX, RELATIVE_SCALE_DEFAULT = 0.1, 5.0, 1.0
TURBO_HZ_MIN, TURBO_HZ_MAX, TURBO_HZ_DEFAULT = 2, 30, 15  # turbo presses per second
OFFSCREEN_HOLD_DEFAULT, OFFSCREEN_SETTLE_DEFAULT = 50, 30  # ms
TURBO_KINDS = ("mouse", "key", "joy", "pad")  # actions that turbo can repeat


def is_vjoy(output: str) -> bool:
    return output.startswith("vjoy:")


def vjoy_device(output: str) -> int | None:
    n = output[5:] if is_vjoy(output) else ""
    return int(n) if n.isdigit() and 1 <= int(n) <= VJOY_MAX_DEVICES else None


def is_x360(output: str) -> bool:
    return output.startswith("x360:")


def x360_pad(output: str) -> int | None:
    n = output[5:] if is_x360(output) else ""
    return int(n) if n.isdigit() and 1 <= int(n) <= X360_MAX_PADS else None


def is_joystick(output: str) -> bool:
    """vJoy or Xbox pad: aim on axes / a stick (no offscreen shot: the axes cover exactly the screen; a reload is
    just a button bound in the game or emulator)."""
    return is_vjoy(output) or is_x360(output)


def valid_output(output) -> bool:
    return isinstance(output, str) and (output == "cursor" or vjoy_device(output) is not None
                                        or x360_pad(output) is not None)


def all_outputs() -> list[str]:
    return (["cursor"] + [f"vjoy:{n}" for n in range(1, VJOY_MAX_DEVICES + 1)]
            + [f"x360:{n}" for n in range(1, X360_MAX_PADS + 1)])


def default_output(slot: int) -> str:
    return "cursor" if slot == 0 else f"vjoy:{slot}"


def default_mapping(output: str = "cursor") -> dict[str, Action]:
    if is_vjoy(output):
        return {name: Action("joy", str(i + 1)) for i, name in enumerate(INPUTS)}
    if is_x360(output):
        return {name: Action("pad", b) for name, b in zip(INPUTS, ("A", "B", "X", "BACK", "START"))}
    m = {name: Action("none") for name in INPUTS}
    m["TRIGGER"] = Action("mouse", "left")
    return m


@dataclass
class CalibrationEntry:
    """A calibration made on one monitor (identified by its uid, else device name, and resolution)."""
    monitor: Monitor
    h: list[list[float]]


def _same_monitor(a: Monitor | None, b: Monitor | None) -> bool:
    return a is not None and b is not None and same_screen(a, b) and (a.w, a.h) == (b.w, b.h)


@dataclass
class Profile:
    """Settings of one gun tab (slot). `port_id` is the physical gun assigned to it, or None."""
    port_id: str | None = None
    name: str = "Pistolet 1"
    calibration: list[list[float]] | None = None
    monitor: Monitor | None = None
    mapping: dict[str, Action] = field(default_factory=default_mapping)
    offscreen_hold_ms: int = OFFSCREEN_HOLD_DEFAULT
    offscreen_settle_ms: int = OFFSCREEN_SETTLE_DEFAULT
    output: str = "cursor"  # "cursor" or "vjoy:N"
    calibrations: list[CalibrationEntry] = field(default_factory=list)  # one per monitor, newest last
    turbo: list[str] = field(default_factory=list)  # gun inputs that repeat while held
    turbo_hz: int = TURBO_HZ_DEFAULT
    smoothing: bool = False  # One Euro aim smoothing (gaime.smoothing)
    smoothing_strength: int = 5  # 1-10
    pad_stick: str = "right"  # Xbox pad output: the stick that aims (PC games aim / look with the right one)
    pad_velocity: bool = False  # Xbox pad output: the stick follows the aim's speed (gaime.pad_velocity)
    pad_velocity_scale: float = SCALE_DEFAULT
    pad_deadzone: int = DEADZONE_DEFAULT  # % of the stick the game ignores
    pad_gestures: bool = False  # Xbox pad output: a fast sweep flicks the other stick (gaime.pad_gesture)
    pad_gesture_pct: int = THRESHOLD_DEFAULT  # % of the screen a sweep must cover
    pad_gesture_ms: int = WINDOW_DEFAULT_MS  # ... within this time
    pad_gesture_target: str = "stick"  # Xbox pad: a gesture flicks the other stick ("stick") or presses the d-pad
    vjoy_gesture_target: str = "arrows"  # vJoy: a gesture taps an arrow key ("arrows") or joystick buttons 6-9
    calibration_transferred: bool = field(default=False, compare=False)  # active one moved from another monitor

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
    start_minimized: bool = False  # start hidden in the tray instead of opening the settings window
    mapping_shown: bool = False  # the button mapping panel is unfolded (settings window, all gun tabs)
    camera_info_shown: bool = False  # the camera tab's stream + device information panel is unfolded
    run_as_admin: bool = False  # restart elevated (UAC) so games run as administrator take our input (gaime.elevation)
    language: str | None = None  # None: not chosen yet, follow Windows' display language
    notifications: bool = True
    last_tab: int = 0  # settings window tab shown last
    game_monitor: Monitor | None = None  # shared by all gun tabs; None = the primary monitor
    pause_hotkey: list[int] = field(default_factory=lambda: list(DEFAULT_HOTKEY))  # [modifiers, vk]
    cursor_relative: bool = False  # cursor output sends relative moves (DirectInput games, e.g. ePSXe)
    relative_scale: float = RELATIVE_SCALE_DEFAULT  # sensitivity of the relative moves
    cursor_paused: bool = False  # the user's cursor pause, kept across restarts
    camera_resolution: list[int] = field(default_factory=lambda: [640, 360])  # camera tab preview only

    def slot_for_port(self, port: str) -> int | None:
        return next((i for i, s in enumerate(self.slots) if s.port_id == port), None)


def valid_relative_scale(v) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return RELATIVE_SCALE_DEFAULT
    return round(min(max(float(v), RELATIVE_SCALE_MIN), RELATIVE_SCALE_MAX), 1)


def valid_turbo(v) -> list[str]:
    if not isinstance(v, list):
        return []
    return [name for i, name in enumerate(v) if name in INPUTS and name not in v[:i]]


def valid_turbo_hz(v) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return TURBO_HZ_DEFAULT
    return int(min(max(round(v), TURBO_HZ_MIN), TURBO_HZ_MAX))


def valid_camera_resolution(v) -> list[int]:
    ok = (isinstance(v, list) and len(v) == 2
          and all(isinstance(n, int) and not isinstance(n, bool) and 0 < n <= 10000 for n in v))
    return list(v) if ok else [640, 360]


def valid_pad_velocity_scale(v) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return SCALE_DEFAULT
    return round(min(max(float(v), SCALE_MIN), SCALE_MAX), 1)


def valid_pad_deadzone(v) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return DEADZONE_DEFAULT
    return int(min(max(round(v), 0), DEADZONE_MAX))


def valid_pad_gesture_ms(v) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return WINDOW_DEFAULT_MS
    return int(min(max(round(v), WINDOW_MIN_MS), WINDOW_MAX_MS))


def valid_pad_gesture_pct(v) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return THRESHOLD_DEFAULT
    return int(min(max(round(v), THRESHOLD_MIN), THRESHOLD_MAX))


def valid_smoothing_strength(v) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return 5
    return int(min(max(round(v), 1), 10))


def default_path() -> Path:
    return Path(os.environ.get("APPDATA", Path.home())) / "GaimeLightgun" / "config.json"


_MOUSE_BUTTONS = ("left", "right", "middle")


def _valid_action(v, output: str = "cursor") -> Action | None:
    if not isinstance(v, dict):
        return None
    kind, value = v.get("kind"), str(v.get("value", ""))
    if kind == "joy":
        return Action("joy", value) if is_vjoy(output) and value.isdigit() and 1 <= int(value) <= JOY_BUTTONS             else None
    if kind == "pad":
        return Action("pad", value) if is_x360(output) and value in PAD_BUTTONS else None
    if kind == "offscreen":
        return None if is_joystick(output) else Action(kind)
    if kind in ("none", "pause"):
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


def active_calibration(entries: list[CalibrationEntry], monitor: Monitor) -> tuple[list[list[float]] | None, bool]:
    """The calibration made on `monitor` (False), else the newest one moved onto it (True), else (None, False)."""
    from gaime.calibration import retarget_homography
    for e in entries:
        if _same_monitor(e.monitor, monitor):
            if (e.monitor.x, e.monitor.y) == (monitor.x, monitor.y):
                return e.h, False
            m = e.monitor  # same screen moved on the desktop: shift the calibration with it (still exact)
            return retarget_homography(e.h, (m.x, m.y, m.w, m.h), (monitor.x, monitor.y, monitor.w, monitor.h)), False
    if not entries:
        return None, False
    src = entries[-1].monitor
    return retarget_homography(entries[-1].h, (src.x, src.y, src.w, src.h),
                               (monitor.x, monitor.y, monitor.w, monitor.h)), True


def apply_game_monitor(cfg: "Config", monitor: Monitor | None = None) -> None:
    """Set the shared game monitor (if given) and recompute every tab's active calibration for it."""
    if monitor is not None:
        cfg.game_monitor = monitor
    gm = cfg.game_monitor
    for p in cfg.slots:
        if gm is None:  # unknown yet: keep the newest calibration as it was made
            newest = p.calibrations[-1] if p.calibrations else None
            p.calibration, p.monitor = (newest.h, newest.monitor) if newest else (None, None)
            p.calibration_transferred = False
        else:
            p.calibration, p.calibration_transferred = active_calibration(p.calibrations, gm)
            p.monitor = gm if p.calibration is not None else None


def store_calibration(p: Profile, monitor: Monitor, h: list[list[float]]) -> None:
    """Remember a new calibration for `monitor` (replacing the old one for it) and make it active."""
    p.calibrations = [e for e in p.calibrations if not _same_monitor(e.monitor, monitor)]
    p.calibrations.append(CalibrationEntry(monitor, h))
    p.calibration, p.monitor, p.calibration_transferred = h, monitor, False


def _calibrations_from(d: dict) -> list[CalibrationEntry]:
    out = []
    for e in d.get("calibrations") or []:
        try:
            h = _valid_calibration(e.get("h"))
            if h is not None:
                out.append(CalibrationEntry(Monitor(**e["monitor"]), h))
        except (TypeError, KeyError, AttributeError):
            continue
    if not out:  # old format: the single active calibration with its monitor
        h, mon = _valid_calibration(d.get("calibration")), d.get("monitor")
        if h is not None and isinstance(mon, dict):
            out.append(CalibrationEntry(Monitor(**mon), h))
    return out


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
        offscreen_hold_ms=int(d.get("offscreen_hold_ms", OFFSCREEN_HOLD_DEFAULT)),
        offscreen_settle_ms=int(d.get("offscreen_settle_ms", OFFSCREEN_SETTLE_DEFAULT)),
        output=output,
        calibrations=_calibrations_from(d),
        turbo=valid_turbo(d.get("turbo")),
        turbo_hz=valid_turbo_hz(d.get("turbo_hz", TURBO_HZ_DEFAULT)),
        smoothing=d.get("smoothing") is True,
        smoothing_strength=valid_smoothing_strength(d.get("smoothing_strength", 5)),
        pad_stick=d.get("pad_stick") if d.get("pad_stick") in ("left", "right") else "right",
        pad_velocity=d.get("pad_velocity") is True,
        pad_velocity_scale=valid_pad_velocity_scale(d.get("pad_velocity_scale", SCALE_DEFAULT)),
        pad_deadzone=valid_pad_deadzone(d.get("pad_deadzone", DEADZONE_DEFAULT)),
        pad_gestures=d.get("pad_gestures") is True,
        pad_gesture_pct=valid_pad_gesture_pct(d.get("pad_gesture_pct", THRESHOLD_DEFAULT)),
        pad_gesture_ms=valid_pad_gesture_ms(d.get("pad_gesture_ms", WINDOW_DEFAULT_MS)),
        pad_gesture_target=d.get("pad_gesture_target") if d.get("pad_gesture_target") in ("stick", "dpad") else "stick",
        vjoy_gesture_target=d.get("vjoy_gesture_target") if d.get("vjoy_gesture_target") in ("arrows", "buttons")
        else "arrows",
    )


def mapping_for_output(mapping: dict, old: str, new: str) -> dict:
    """Default mapping follows the output; a customised one is kept, minus buttons the new output lacks
    (joystick buttons need vJoy, pad buttons need an Xbox pad)."""
    if mapping == default_mapping(old):
        return default_mapping(new)
    lost = {kind for kind, kept in (("joy", is_vjoy(new)), ("pad", is_x360(new)), ("offscreen", not is_joystick(new)))
            if not kept}
    return {k: (Action("none") if a.kind in lost else a) for k, a in mapping.items()}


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


def backup_path(path: Path) -> Path:
    return path.with_name(path.name + ".bak")


def write_durable(path: Path, text: str, backup: bool = False) -> None:
    """Write `text` so a crash or power loss leaves either the old file or the new one, never a broken one: the data
    is forced to disk (fsync) before the new file replaces the old. With backup, the old file is kept as .bak."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    if backup and path.exists():
        os.replace(path, backup_path(path))  # the previous save, already on disk
    os.replace(tmp, path)


def load(path: Path) -> Config:
    """The saved settings. A broken file (e.g. zeros after a crash) is kept as .bad and the previous save (.bak)
    is used instead; defaults only when neither can be read."""
    if not path.exists() and not backup_path(path).exists():
        return Config()
    for candidate in (path, backup_path(path)):
        if not candidate.exists():
            continue
        try:
            text = candidate.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            cfg = None
        else:
            cfg = _parse(text)
        if cfg is not None:
            return cfg
        if candidate == path:
            try:
                os.replace(path, path.with_name(path.name + ".bad"))
            except OSError:
                pass
    return Config()


def _parse(text: str) -> "Config | None":
    try:
        d = json.loads(text)
        raw = d["slots"] if "slots" in d else _migrated_profile(d.get("profiles", []))
        slots = [_profile_from(raw[i], i) if i < len(raw) else Profile.for_slot(i) for i in range(SLOT_COUNT)]
        _dedupe_outputs(slots)
        gm = d.get("game_monitor")
        raw_monitors = [r.get("monitor") for r in raw if isinstance(r, dict)]
        game_monitor = Monitor(**gm) if isinstance(gm, dict) else next(  # migration: tab 1's monitor, then tab 2's
            (Monitor(**m) for m in raw_monitors if isinstance(m, dict)),
            next((s.calibrations[-1].monitor for s in slots if s.calibrations), None))
        lang = d.get("language")
        cfg = Config(slots=slots, autostart=bool(d.get("autostart", False)),
                      start_minimized=d.get("start_minimized") is True,
                      run_as_admin=d.get("run_as_admin") is True,
                      mapping_shown=d.get("mapping_shown") is True,
                      camera_info_shown=d.get("camera_info_shown") is True,
                      language=lang if lang in LANGUAGES else None,
                      notifications=bool(d.get("notifications", True)),
                      last_tab=d["last_tab"] if isinstance(d.get("last_tab"), int) else 0,
                      pause_hotkey=_valid_hotkey_value(d.get("pause_hotkey")),
                      cursor_relative=d.get("cursor_relative") is True,
                      relative_scale=valid_relative_scale(d.get("relative_scale", RELATIVE_SCALE_DEFAULT)),
                      cursor_paused=d.get("cursor_paused") is True,
                      camera_resolution=valid_camera_resolution(d.get("camera_resolution")),
                      game_monitor=game_monitor)
        apply_game_monitor(cfg)
        return cfg
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def save(cfg: Config, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"autostart": cfg.autostart, "start_minimized": cfg.start_minimized, "run_as_admin": cfg.run_as_admin, "mapping_shown": cfg.mapping_shown, "camera_info_shown": cfg.camera_info_shown, "language": cfg.language, "notifications": cfg.notifications,
            "last_tab": cfg.last_tab,
            "pause_hotkey": list(cfg.pause_hotkey),
            "cursor_relative": cfg.cursor_relative, "relative_scale": cfg.relative_scale,
            "cursor_paused": cfg.cursor_paused, "camera_resolution": list(cfg.camera_resolution),
            "game_monitor": asdict(cfg.game_monitor) if cfg.game_monitor else None,
            "slots": [{k: v for k, v in asdict(p).items() if k != "calibration_transferred"} for p in cfg.slots]}
    write_durable(path, json.dumps(data, indent=2, ensure_ascii=False), backup=True)
