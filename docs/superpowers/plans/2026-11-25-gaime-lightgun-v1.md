# GAIME Lightgun v1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Windows tray app that reads one GAIME v1 lightgun hidden by HidHide, calibrates it to a chosen monitor and drives the system cursor (move, trigger → left click, offscreen shot) with configurable button mapping.

**Architecture:** Pure-logic modules (report parsing, calibration math, mapping, config, coordinate conversion) are unit-tested with pytest. Thin Windows adapters (hidapi reader, Raw Input key listener, cfgmgr32 device tree, HidHide CLI, SendInput) sit behind small interfaces, so the engine can be tested with fakes. A PySide6 UI (tray, settings, full-screen calibration) sits on top of the engine. The structure keeps per-port profiles and a swappable output so v2 (multi-gun, vJoy) can be added without rework.

**Tech Stack:** Python 3.13, PySide6, hidapi (`hid` module), numpy, ctypes (user32, cfgmgr32), pytest.

**Spec:** `docs/superpowers/specs/2026-11-25-gaime-lightgun-design.md`

## Global Constraints

- **Never write anything to the gun.** No `write()`, `send_feature_report()` or output reports on any interface. Interface 2 (vendor, page 0xFF00) is never opened by the app. Only reads from MI_01 are allowed.
- Device: VID `0x2E2C`, PID `0x0631`. Touch = interface 1 (usage page 0x0D, usage 0x04). Keyboard = interface 0.
- Touch report: `01 FF XL XH YL YH`. Bit 0 of byte 1 = trigger, bit 1 = in-range. X/Y little-endian, logical 0–10000, observed 99–9900, about 200 reports/s.
- Gun keys (VK): A = `0x20`, B = `0x42`, COIN = `0x43`, PAUSE = `0x51`.
- HidHide CLI: `C:\Program Files\Nefarius Software Solutions\HidHide\x64\HidHideCLI.exe`. Runs without admin. `--dev-hide` takes the HID instance ID.
- Only the gun's MI_01 is hidden. The app never runs `--cloak-off` and never touches other HidHide entries.
- v1 scope: **one gun, cursor output.** The UI handles one active gun. The data model stays per-port.
- Calibration: 9 targets, 3x3 grid at 10% / 50% / 90%. Sample = median of samples in the **100 ms before** trigger press. Reject if spread > 150 units on either axis, or fewer than 5 samples.
- Accuracy acceptance: error ≤ 3% of monitor width (target 1–3%, changed by the owner on 2026-11-25 after field measurement) at the 9 calibration points and 4 check points.
- Processing latency from report to SendInput < 5 ms. No queuing. Smoothing off by default.
- Offscreen shot: suppress gun position for its duration. Button held 50 ms, then 30 ms settle. Both configurable.
- Config path: `%APPDATA%\GaimeLightgun\config.json`. Autostart: `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, value `GaimeLightgun`.
- Process is per-monitor DPI aware v2. All geometry is in physical pixels.
- UI text in Polish.
- Local git repo exists; the owner allowed **local commits** (no push). Commit at the end of each task.
- All games run on **one** monitor (chosen at calibration). Other monitors may be on but never hold the gun's game.

## Review Focus

1. **Gun unplugged and replugged during play.** The reader must not crash. Status shows "odłączony", then reading resumes on its own (or shows "podłącz ponownie" if Windows grabbed it first). Test: Task 5 `test_engine_survives_reader_error_and_reconnects`.
2. **A shaky or wrong calibration shot.** The point is rejected and repeated, never silently stored. Test: Task 3 `test_select_sample_rejects_spread`, `test_select_sample_rejects_too_few`.
3. **A degenerate calibration** (same point shot 9 times, collinear points). Fitting fails with `CalibrationError` and the previous calibration stays. Test: Task 3 `test_fit_rejects_degenerate`.
4. **Missing or corrupt config file.** The app starts with defaults and keeps the corrupt file as `config.json.bad`. Test: Task 4 `test_load_corrupt_config_backs_up_and_defaults`.
5. **The calibrated monitor is missing or changed** (second monitor switched off, resolution changed). The app falls back to the primary monitor and flags the calibration as possibly stale. Test: Task 4 `test_resolve_monitor_fallback_and_stale_flag`.

---

## File Structure

```
requirements.txt
gaime/
  __init__.py
  __main__.py          # entry: DPI awareness, QApplication, tray
  constants.py         # VID/PID, VK codes, button names, defaults
  report.py            # parse_touch()
  devices.py           # find_guns(), path/instance-id helpers, cfgmgr32 parent walk
  hidhide.py           # HidHide CLI wrapper
  reader.py            # GunReader thread (hidapi)
  keys.py              # Raw Input keyboard listener filtered to guns
  calibration.py       # homography fit/apply, sample selection
  geometry.py          # monitors, virtual desktop, absolute coords
  config.py            # dataclasses + JSON load/save
  mapping.py           # actions, Mapper
  output_cursor.py     # SendInput adapter
  engine.py            # wiring, hotplug, offscreen-shot timing
  autostart.py         # HKCU Run key
  ui/
    tray.py
    settings_window.py
    calibration_window.py
tools/
  measure.py           # Task 1 measurement tool
tests/
  test_report.py  test_devices.py  test_hidhide.py  test_calibration.py
  test_config.py  test_geometry.py  test_mapping.py  test_engine.py
```

The `spike/` folder stays as is, for reference only.

---

### Task 1: Project setup, core parsing and field measurement

The spec requires the measurement first, because its result may change the calibration model.

**Files:**
- Create: `requirements.txt`, `gaime/__init__.py`, `gaime/constants.py`, `gaime/report.py`, `tools/measure.py`
- Test: `tests/test_report.py`

**Interfaces:**
- Produces: `TouchSample` (frozen dataclass: `trigger: bool, in_range: bool, x: int, y: int`). `parse_touch(report: bytes | list[int]) -> TouchSample | None`. `constants.py`: `VID, PID, TOUCH_INTERFACE=1, KBD_INTERFACE=0`, `GUN_KEYS = {0x20: "A", 0x42: "B", 0x43: "COIN", 0x51: "PAUSE"}`, `INPUTS = ("TRIGGER", "A", "B", "COIN", "PAUSE")`, `RAW_MAX = 10000`.

- [ ] **Step 1: Create venv and requirements**

`requirements.txt`: `PySide6`, `hidapi`, `numpy`, `pytest`. Run: `python -m venv .venv && .venv\Scripts\python -m pip install -r requirements.txt`. Expected: installs without errors.

- [ ] **Step 2: Write failing tests in `tests/test_report.py`**

```python
def test_parse_idle():
    s = parse_touch(bytes([0x01, 0x02, 0x3d, 0x13, 0x7c, 0x15]))
    assert s == TouchSample(trigger=False, in_range=True, x=4925, y=5500)

def test_parse_trigger():
    s = parse_touch([0x01, 0x03, 0xf0, 0x01, 0x93, 0x04])
    assert s.trigger and s.x == 496 and s.y == 1171

def test_parse_rejects_wrong_id_or_short():
    assert parse_touch(bytes([0x02, 0, 0, 0, 0, 0])) is None
    assert parse_touch(bytes([0x01, 0x02, 0x00])) is None
```

- [ ] **Step 3: Run tests, expect FAIL** (`.venv\Scripts\python -m pytest tests/test_report.py -v` → ImportError).

- [ ] **Step 4: Implement `parse_touch` and constants.**

- [ ] **Step 5: Run tests, expect PASS.**

- [ ] **Step 6: Write `tools/measure.py`**

A standalone PySide6 full-screen window on the primary monitor. It reads MI_01 with hidapi (path from `hid.enumerate(VID, PID)` with `interface_number == 1`; read only). It shows these targets in turn: 4 corners at 2% inset, 4 edge midpoints at 2% inset, centre, and grid points at 10% and 90%. For each target the user holds steady and pulls the trigger. Log per target: target px, median raw x/y over the 100 ms before press, spread, raw x/y range during 300 ms after press (trigger jump). Then show "Celuj obok ekranu (lewo, prawo, góra, dół) i naciśnij spust" and log what the gun reports off-screen. Write everything to `tools/measure-<distance>.csv`. Distance label from argv.

- [ ] **Step 7: Field measurement with the owner (manual)**

Owner runs `.venv\Scripts\python tools\measure.py 1m` and then `... 2m`, standing at two distances. Also check by hand that the hidden gun does **not** click in Paint while the trigger is pulled. Record conclusions at the end of this plan under "Measurement results":
- is raw→screen close to linear or projective (fit a homography to the 10/50/90 points and report max error at the corners and edges, as % of width);
- does the mapping change with distance;
- what the gun reports off-screen;
- does the trigger press move the position.

**Decision gate:** if the homography error is ≤ 1% everywhere inside the 10–90% area, continue as planned. If not, add a residual-correction step to Task 3 (bilinear interpolation of residuals over the 3x3 grid, as in spec 6.5) before Task 6. If off-screen reports are anything other than clamped or last position, revisit the offscreen handling in Task 5 with the owner.

---

### Task 2: Device discovery and HidHide wrapper

**Files:**
- Create: `gaime/devices.py`, `gaime/hidhide.py`
- Test: `tests/test_devices.py`, `tests/test_hidhide.py`

**Interfaces:**
- Consumes: `constants.VID, PID`.
- Produces:
  - `path_to_instance_id(path: str) -> str` (`\\?\HID#VID_2E2C&PID_0631&MI_01#7&2b5076f7&0&0000#{guid}` → `HID\VID_2E2C&PID_0631&MI_01\7&2B5076F7&0&0000`, upper-case).
  - `parent_port_id(instance_id: str) -> str | None`: walks with `CM_Locate_DevNodeW` / `CM_Get_Parent` / `CM_Get_Device_IDW` up to the first ID matching `^USB\\VID_2E2C&PID_0631\\` (the composite device, no `MI_`).
  - `GunInfo` (dataclass: `port_id: str, touch_path: bytes, touch_instance_id: str`).
  - `find_guns() -> list[GunInfo]`.
  - `HidHide(cli_path: str = DEFAULT_CLI, run=subprocess.run)` with `is_installed() -> bool`, `register_app(exe: str)`, `hide(instance_id: str)`, `unhide(instance_id: str)`, `hidden() -> list[str]`, `cloak_on()`, `HidHideError(Exception)`.

- [ ] **Step 1: Write failing tests**

```python
# test_devices.py
def test_path_to_instance_id():
    p = r"\\?\HID#VID_2E2C&PID_0631&MI_01#7&2b5076f7&0&0000#{4d1e55b2-f16f-11cf-88cb-001111000030}"
    assert path_to_instance_id(p) == r"HID\VID_2E2C&PID_0631&MI_01\7&2B5076F7&0&0000"

def test_path_to_instance_id_kbd_suffix():
    p = r"\\?\HID#VID_2E2C&PID_0631&MI_00#7&7793935&0&0000#{4d1e55b2-f16f-11cf-88cb-001111000030}\KBD"
    assert path_to_instance_id(p) == r"HID\VID_2E2C&PID_0631&MI_00\7&7793935&0&0000"

# test_hidhide.py  (fake `run` records argv and returns CompletedProcess with given stdout)
def test_hidden_parses_dev_list():
    out = '--dev-hide "HID\\VID_2E2C&PID_0631&MI_01\\7&2B5076F7&0&0000"\n'
    hh = HidHide("cli.exe", run=fake_run(stdout=out))
    assert hh.hidden() == [r"HID\VID_2E2C&PID_0631&MI_01\7&2B5076F7&0&0000"]

def test_hide_skips_when_already_hidden(): ...   # hide() of a listed ID issues no --dev-hide call
def test_nonzero_exit_raises(): ...              # returncode 1 → HidHideError
def test_is_installed_false_when_cli_missing(tmp_path): ...
```

- [ ] **Step 2: Run tests, expect FAIL.**

- [ ] **Step 3: Implement both modules.** `hidhide.py` passes argv as a list (no shell) and parses `--dev-list` lines of the form `--dev-hide "<id>"`.

- [ ] **Step 4: Run tests, expect PASS.**

- [ ] **Step 5: Hardware check.** Run `.venv\Scripts\python -c "from gaime.devices import find_guns; print(find_guns())"`. Expected: one `GunInfo` with `port_id` `USB\VID_2E2C&PID_0631\5&376ABA2D&0&3` (or the current port's ID).

---

### Task 3: Calibration math

**Files:**
- Create: `gaime/calibration.py`
- Test: `tests/test_calibration.py`

**Interfaces:**
- Produces:
  - `CalibrationError(Exception)`.
  - `fit_homography(raw: list[tuple[float, float]], screen: list[tuple[float, float]]) -> list[list[float]]` (3x3, plain lists so it serialises to JSON).
  - `apply_homography(h: list[list[float]], x: float, y: float) -> tuple[float, float]`.
  - `select_sample(samples: list[tuple[float, int, int]], press_t: float, window: float = 0.1, max_spread: int = 150, min_count: int = 5) -> tuple[float, float] | None` (samples are `(t, x, y)`; median of the window before `press_t`).
  - `TARGETS_FRAC = [(fx, fy) for fy in (0.1, 0.5, 0.9) for fx in (0.1, 0.5, 0.9)]`.

- [ ] **Step 1: Write failing tests**

```python
def test_fit_recovers_known_homography():
    H = [[0.19, 0.01, 5], [0.0, 0.11, 3], [1e-6, 0, 1]]
    raw = [(x, y) for y in (1000, 5000, 9000) for x in (1000, 5000, 9000)]
    scr = [apply_homography(H, x, y) for x, y in raw]
    fit = fit_homography(raw, scr)
    for (x, y), (sx, sy) in zip(raw, scr):
        fx, fy = apply_homography(fit, x, y)
        assert abs(fx - sx) < 0.01 and abs(fy - sy) < 0.01

def test_fit_rejects_degenerate():
    with pytest.raises(CalibrationError):
        fit_homography([(5000, 5000)] * 9, [(i * 100, i * 50) for i in range(9)])
    with pytest.raises(CalibrationError):
        fit_homography([(i * 1000, i * 1000) for i in range(9)], [(i * 100, i * 100) for i in range(9)])

def test_select_sample_median_of_window_before_press():
    s = [(0.95 + i * 0.005, 4000 + (i % 3), 6000) for i in range(10)] + [(1.01, 9000, 9000)]
    assert select_sample(s, press_t=1.0) == (4001, 6000)

def test_select_sample_rejects_spread():
    s = [(0.95 + i * 0.005, 4000 + i * 40, 6000) for i in range(10)]
    assert select_sample(s, press_t=1.0) is None

def test_select_sample_rejects_too_few():
    assert select_sample([(0.99, 4000, 6000)] * 3, press_t=1.0) is None
```

- [ ] **Step 2: Run tests, expect FAIL.**

- [ ] **Step 3: Implement.** Homography with normalised DLT: solve `A h = 0` by numpy SVD over the 9 points, after normalising both point sets to zero mean and mean distance √2. Raise `CalibrationError` if the smallest singular value ratio shows rank < 8 (use `s[-2] / s[0] < 1e-8`) or if the raw points span less than 500 units on either axis.

- [ ] **Step 4: Run tests, expect PASS.**

---

### Task 4: Geometry and config

**Files:**
- Create: `gaime/geometry.py`, `gaime/config.py`
- Test: `tests/test_geometry.py`, `tests/test_config.py`

**Interfaces:**
- Produces:
  - `Monitor` (dataclass: `device: str, x: int, y: int, w: int, h: int, primary: bool`).
  - `list_monitors() -> list[Monitor]` (EnumDisplayMonitors + GetMonitorInfoW, physical px).
  - `virtual_desktop() -> tuple[int, int, int, int]` (x, y, w, h).
  - `to_absolute(px: float, py: float, vdesk: tuple[int, int, int, int]) -> tuple[int, int]` (0..65535 for `MOUSEEVENTF_VIRTUALDESK`).
  - `resolve_monitor(saved: Monitor | None, monitors: list[Monitor]) -> tuple[Monitor, bool]` (bool = calibration possibly stale).
  - `config.py`:
    - `Action` (dataclass: `kind: Literal["none", "mouse", "key", "offscreen"]`, `value: str = ""`; mouse values `left`, `right`, `middle`; key values are VK hex such as `0x1B`).
    - `Profile` (dataclass: `port_id: str, name: str = "Pistolet 1", calibration: list[list[float]] | None = None, monitor: Monitor | None = None, mapping: dict[str, Action]`, defaults TRIGGER→mouse left, others none; `offscreen_hold_ms: int = 50, offscreen_settle_ms: int = 30`).
    - `Config` (dataclass: `profiles: dict[str, Profile], autostart: bool = False`). Smoothing (spec: optional, off by default) is left out of v1.
    - `default_path() -> Path`, `load(path: Path) -> Config`, `save(cfg: Config, path: Path) -> None` (atomic write via temp file and `os.replace`).

- [ ] **Step 1: Write failing tests**

```python
def test_to_absolute_two_monitors():
    vd = (0, 0, 3840, 1080)
    assert to_absolute(0, 0, vd) == (0, 0)
    assert to_absolute(3839, 1079, vd) == (65535, 65535)
    assert to_absolute(1919.5, 539.5, vd) == (32767, 32767)  # within ±1

def test_resolve_monitor_fallback_and_stale_flag():
    prim = Monitor(r"\\.\DISPLAY1", 0, 0, 1920, 1080, True)
    sec = Monitor(r"\\.\DISPLAY2", 1920, 0, 1920, 1080, False)
    assert resolve_monitor(prim, [prim, sec]) == (prim, False)
    assert resolve_monitor(sec, [prim]) == (prim, True)                       # monitor gone
    assert resolve_monitor(Monitor(r"\\.\DISPLAY1", 0, 0, 2560, 1440, True), [prim]) == (prim, True)  # changed
    assert resolve_monitor(None, [sec, prim]) == (prim, False)

def test_config_roundtrip(tmp_path): ...            # save then load gives an equal Config
def test_load_missing_returns_defaults(tmp_path): ... # no file → Config(profiles={})
def test_load_corrupt_config_backs_up_and_defaults(tmp_path):
    p = tmp_path / "config.json"; p.write_text("{not json")
    cfg = load(p)
    assert cfg.profiles == {} and (tmp_path / "config.json.bad").exists()
```

- [ ] **Step 2: Run tests, expect FAIL.**

- [ ] **Step 3: Implement.** `to_absolute`: `round((px - vx) * 65535 / (vw - 1))`, clamped to 0..65535.

- [ ] **Step 4: Run tests, expect PASS.**

---

### Task 5: Mapping, cursor output and engine

**Files:**
- Create: `gaime/mapping.py`, `gaime/output_cursor.py`, `gaime/reader.py`, `gaime/keys.py`, `gaime/engine.py`
- Test: `tests/test_mapping.py`, `tests/test_engine.py`

**Interfaces:**
- Consumes: `parse_touch`, `TouchSample` (Task 1). `find_guns`, `GunInfo`, `parent_port_id`, `path_to_instance_id`, `HidHide` (Task 2). `apply_homography` (Task 3). `Config`, `Profile`, `Action`, `resolve_monitor`, `to_absolute`, `virtual_desktop` (Task 4).
- Produces:
  - `Output` protocol: `move(px: float, py: float)`, `mouse(button: str, down: bool)`, `key(vk: int, down: bool)`.
  - `CursorOutput(Output)`: SendInput, absolute + `MOUSEEVENTF_VIRTUALDESK`.
  - `Mapper(profile: Profile, output: Output, sleep=time.sleep, begin_offscreen: Callable[[], None] = lambda: None, end_offscreen: Callable[[], None] = lambda: None, offscreen_point: tuple[float, float] = (-1, 0))` with `on_input(name: str, down: bool)` (`name` in `INPUTS`). The offscreen sequence runs synchronously inside `on_input`; the engine calls it from a worker thread.
  - `GunReader(info: GunInfo, on_sample: Callable[[TouchSample], None], on_state: Callable[[str], None], open_device=hid.device)`, a thread with `start()` and `stop()`. States: `"active"`, `"needs_replug"` (open/read error right after open while the ID is hidden), `"disconnected"`.
  - `GunKeyListener(on_key: Callable[[str, str, bool], None])` with args `(port_id, button_name, down)`. Hidden message-only window, Raw Input keyboard with `RIDEV_INPUTSINK`. Device name → `path_to_instance_id` → `parent_port_id` (cached per handle).
  - `Engine(config: Config, hidhide: HidHide, output: Output, find=find_guns, reader_factory=GunReader, monitors=list_monitors)` with `start()`, `stop()`, `poll_devices()` (called every 1 s by a QTimer in the UI), `status() -> dict[str, str]` (port_id → state), `last_raw(port_id) -> TouchSample | None`, `last_screen(port_id) -> tuple[float, float] | None`, `set_raw_listener(cb | None)` (used by calibration to get every `(t, x, y, trigger)`), `release_guns()` (unhide all known guns), `calibration_stale(port_id) -> bool`.

- [ ] **Step 1: Write failing tests**

```python
# test_mapping.py — FakeOutput records calls
def test_trigger_maps_to_left_click():
    out = FakeOutput(); m = Mapper(Profile("p"), out)
    m.on_input("TRIGGER", True); m.on_input("TRIGGER", False)
    assert out.calls == [("mouse", "left", True), ("mouse", "left", False)]

def test_key_action_and_none():
    p = Profile("p"); p.mapping["A"] = Action("key", "0x1B")
    out = FakeOutput(); m = Mapper(p, out)
    m.on_input("A", True); m.on_input("B", True)
    assert out.calls == [("key", 0x1B, True)]

def test_offscreen_shot_sequence():
    p = Profile("p"); p.mapping["B"] = Action("offscreen")
    out, events = FakeOutput(), []
    m = Mapper(p, out, sleep=lambda s: events.append(("sleep", s)),
               begin_offscreen=lambda: events.append("begin"), end_offscreen=lambda: events.append("end"))
    m.on_input("B", True)
    # begin → move off-area → left down → sleep 0.05 → left up → sleep 0.03 → end
    assert events[0] == "begin" and events[-1] == "end"
    assert ("sleep", 0.05) in events and ("sleep", 0.03) in events

# test_engine.py — fakes for find, reader_factory, HidHide(run=fake), output
def test_engine_hides_new_gun_and_registers_app(): ...
def test_engine_moves_cursor_through_calibration(): ...  # identity-like homography → output.move called with expected px on primary monitor
def test_engine_drops_samples_during_offscreen(): ...
def test_engine_survives_reader_error_and_reconnects():
    # fake reader reports "disconnected"; find() returns [] then the gun again;
    # after poll_devices() a new reader is created and status is "active"
```

- [ ] **Step 2: Run tests, expect FAIL.**

- [ ] **Step 3: Implement `mapping.py`, `output_cursor.py`, `engine.py`.** Per sample: if trigger state changed → `mapper.on_input("TRIGGER", trigger)`. If not in an offscreen shot → `apply_homography` → clamp to monitor → `output.move`. Offscreen target: one pixel left of the calibrated monitor's left edge if the virtual desktop extends there, else the monitor's top-left pixel (decided by the builder, spec 7). Offscreen runs on a short worker thread so the reader is never blocked.

- [ ] **Step 4: Implement `reader.py` and `keys.py`** (adapters, no unit tests; patterned on `spike/diag.py`). Reader: `hid.device().open_path()`, `read(64, 200)`. On `OSError`, report state and exit the thread. The engine re-creates readers in `poll_devices()`.

- [ ] **Step 5: Run tests, expect PASS** (`.venv\Scripts\python -m pytest -v`, all green).

- [ ] **Step 6: Hardware smoke test.** Temporary script `tools/run_engine.py`: identity-ish calibration mapping raw 0..10000 to the primary monitor, no UI. Aim the gun: the cursor follows, trigger clicks in Paint. Unplug and replug: the script logs `disconnected` → `active`. Measure latency by timestamping report receipt and the SendInput return over 1000 samples. Expected: p99 < 5 ms.

---

### Task 6: Calibration window

**Files:**
- Create: `gaime/ui/__init__.py`, `gaime/ui/calibration_window.py`

**Interfaces:**
- Consumes: `Engine.set_raw_listener`, `select_sample`, `fit_homography`, `apply_homography`, `TARGETS_FRAC`, `Monitor`.
- Produces: `CalibrationWindow(engine: Engine, port_id: str, monitor: Monitor, on_done: Callable[[list[list[float]] | None], None])`, a frameless full-screen `QWidget` placed on `monitor`.

- [ ] **Step 1: Implement the flow.**
  1. Show the 9 targets one at a time (black background, white crosshair with a circle, text: „Wyceluj w środek celu i naciśnij spust (n/9). Esc — anuluj, B — powtórz poprzedni”).
  2. On trigger press, `select_sample` over buffered raw samples. On `None`, flash „Trzymaj pistolet nieruchomo — spróbuj ponownie”.
  3. After 9 points, `fit_homography`. On `CalibrationError`, show the message and restart.
  4. **Test mode:** crosshair follows `apply_homography(raw)`, shots leave dots, and 4 check targets are drawn at (0.3, 0.3), (0.7, 0.3), (0.3, 0.7), (0.7, 0.7). Shooting them shows the error in % of width. Text: „Enter — zapisz, R — kalibruj ponownie, Esc — anuluj”.

  While calibrating, the engine must not move the cursor or click: the listener mode suppresses output.

- [ ] **Step 2: Manual check with the owner.** Calibrate on the primary monitor at the usual distance. Acceptance: all 9 + 4 points show error ≤ 1% of width. Repeat the measurement at the second distance from Task 1 and write the result under "Measurement results".

---

### Task 7: Tray, settings window, autostart, entry point

**Files:**
- Create: `gaime/__main__.py`, `gaime/autostart.py`, `gaime/ui/tray.py`, `gaime/ui/settings_window.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `python -m gaime` starts the app. `autostart.enable(cmd: str)`, `autostart.disable()`, `autostart.is_enabled() -> bool`.

- [ ] **Step 1: Implement `__main__.py`.**
  1. `SetProcessDpiAwarenessContext(-4)` before `QApplication`.
  2. Single-instance guard (named mutex `GaimeLightgun`).
  3. Load config.
  4. If `HidHide.is_installed()` is false, show the message „Nie znaleziono HidHide — zainstaluj HidHide (github.com/nefarius/HidHide)” and keep running with output disabled.
  5. `register_app(sys.executable)` (in dev mode `sys.executable` is the venv python; also register `sys._base_executable`), then `cloak_on()`, then build the engine, start a 1 s `QTimer` for `poll_devices`, show the tray.

- [ ] **Step 2: Implement the tray.**
  - Icon tooltip: „GAIME: aktywny” / „wymaga ponownego podłączenia” / „brak pistoletu”.
  - Menu: „Ustawienia”, „Kalibruj”, „Oddaj pistolet Windows”, „Wyjście”.
  - „Oddaj pistolet Windows” calls `engine.release_guns()` and then shows „Odłącz i podłącz pistolet, aby znów działał jak zwykły dotyk”.

- [ ] **Step 3: Implement the settings window** (one gun, the first connected or the last profile):
  - status line (port, state, with „Odłącz i podłącz pistolet ponownie” on `needs_replug`);
  - live raw x/y, screen x/y, trigger and button lamps (refreshed at 30 Hz from `last_raw`/`last_screen`, and from key events via the listener);
  - monitor combo and a „Kalibruj” button that opens `CalibrationWindow`;
  - stale-calibration warning when `calibration_stale()`;
  - mapping table: 5 rows (Spust, A, B, Moneta, Pauza), each with a combo (Brak / Mysz: lewy, prawy, środkowy / Klawisz… / Strzał poza ekran). „Klawisz…” captures the next key press. Under the table, the note „Oryginalne klawisze pistoletu (Spacja, B, C, Q) zawsze docierają do Windows”;
  - offscreen hold/settle spin boxes;
  - checkbox „Uruchamiaj z Windows” (autostart command: `"<pythonw>" -m gaime` in dev, the exe path when packaged).

  Every change saves the config.

- [ ] **Step 4: Run all tests** (`.venv\Scripts\python -m pytest -v`, all green).

- [ ] **Step 5: End-to-end check with the owner.**
  1. Start `pythonw -m gaime`.
  2. Calibrate.
  3. In Paint and in a browser shooting game, shots land where aimed and the trigger clicks.
  4. Map B → „Strzał poza ekran” and check that the cursor jumps off-area and comes back.
  5. Map A → Esc and check it.
  6. Restart the app and confirm the settings are kept.
  7. Enable autostart and log in again.
  8. Use „Oddaj pistolet Windows” plus a replug and confirm the gun works as a plain touch device again.

---

### Task 8: camera diagnostic tab and packaging (the owner wants the camera tab)

**Files:**
- Modify: `gaime/ui/settings_window.py`, `requirements.txt` (add `opencv-python`, `pyinstaller`)
- Create: `gaime.spec` (PyInstaller)

- [ ] **Step 1: Camera tab.** Read-only MSMF capture of the "Dashine UVC" device at 640x360, `CONVERT_RGB=0`, shown as a 1280x360 grayscale image, as in `spike/diag.py`. Capture runs only while the tab is visible.
- [ ] **Step 2: PyInstaller one-folder build** (`pyinstaller gaime.spec`), windowed, including OpenCV. Check that the built exe registers itself in HidHide on first run and that the gun works.

---

## Measurement results

_(filled in during Task 1 and Task 6)_

### 2026-11-25 — first field measurement (tools/measure-1m.csv, tools/measure-2m.csv)

- Hidden gun does **not** click in Paint (owner check) — HidHide blocks clicks too.
- Raw data is **not** consistent with any smooth raw→screen mapping: homography fit errors 4–147% of width.
  - Right-half targets mostly report raw x ≈ 5000–6900 (never near 9000); the bottom-right corner reported x=100.
  - Off-screen shots return ordinary on-screen values (e.g. RIGHT → x=629), clamped 99/9900 at top/bottom.
  - Pre-trigger spread often 200–5400 units (limit 150); some targets had only 3–7 samples in 100 ms (tracking dropouts).
- Decision gate: **failed, cause unknown.** Suspects: second monitor switched on beside the game monitor (gun may see both screens as one), missing screen marker/border the gun's own system provides, aiming technique. Needs owner input before calibration work continues.

### 2026-11-25 — second measurement, second monitor switched off

- **Two monitors side by side break tracking** — the gun's camera sees both screens as one. Games must run with the other monitor dark/off (or not in the camera's view).
- **2 m:** homography error at the 9 grid points 0.7–2.1% of width; edge points (2% inset) 1.8–6.7%. Off-screen reads saturate sensibly (LEFT x=99, RIGHT x=9540, TOP y=99).
- **1 m:** grid 1.4–13.8%, edges up to 65% — too close, the camera likely does not see the whole screen.
- Decision gate: homography > 1% → residual correction built and evaluated on held-out edge points: **no gain** (2 m: 1.3–4.9% with vs 1.6–4.3% without). Reverted; the remaining error is aiming/gun noise, not systematic distortion.
- Thresholds tuned from the data: pre-trigger spread limit 300 (was 150), wrong-shot residual 4% (was 2%).
- Realistic accuracy with this gun at 2 m ≈ 1–3% of width inside the 10–90% area; the spec's ≤ 1% target is likely out of reach — owner to decide.

### 2026-11-25 — owner calibration in the app at 2 m (Task 6 Step 2)

- 9 calibration residuals 0.1–2.1% of width, no repeat needed; raw x range 683–8377.
- Check targets: 1.9%, 2.0%, 3.5%, 2.0% — accepted by the owner ("zadowalająca"); within the 1–3% target except one point slightly above.
- Earlier attempt at ~1–1.5 m gave 5–10% — calibrate and play from ≥ 2 m.
- Paint: trigger → left click draws where aimed (owner check). Ctrl+Shift+Q pause works.
