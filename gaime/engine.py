import logging
import threading
import time
from typing import Callable

from gaime.calibration import apply_homography
from gaime.config import Config, Profile, is_joystick, is_vjoy, is_x360, mapping_for_output, vjoy_device, x360_pad
from gaime.constants import INPUTS, RAW_MAX
from gaime.devices import GunInfo, find_guns
from gaime.geometry import Monitor, list_monitors, resolve_monitor, virtual_desktop
from gaime.hidhide import HidHideError
from gaime.mapping import Mapper, Output
from gaime.smoothing import AimSmoother
from gaime.report import TouchSample
from gaime.winusb_keys import is_winusb

log = logging.getLogger(__name__)
RawListener = Callable[[float, int, int, bool], None]
ButtonListener = Callable[[str, str, bool], None]


def _spawn_thread(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, daemon=True).start()


def default_output_factory(spec: str) -> Output:
    if is_vjoy(spec):
        from gaime.output_vjoy import VJoyOutput
        return VJoyOutput(vjoy_device(spec))
    if is_x360(spec):
        from gaime.output_vigem import X360Output
        return X360Output(x360_pad(spec))
    from gaime.output_cursor import CursorOutput
    return CursorOutput()


class _Gun:
    """Per physical gun (USB port): reader, connection state, last raw sample, button states."""

    def __init__(self, info: GunInfo):
        self.info = info
        self.reader = None
        self.state = "disconnected"
        self.prev_trigger = False
        self.raw: TouchSample | None = None
        self.buttons = {name: False for name in INPUTS}
        self.key_driver: str | None = None
        self.key_reader = None
        self.smoother = AimSmoother()


class _Slot:
    """Per settings tab: output, mapper, offscreen flag, last screen position."""

    def __init__(self, output: Output):
        self.output = output
        self.mapper: Mapper | None = None
        self.offscreen = False
        self.screen: tuple[float, float] | None = None
        self.monitor_rect: tuple[int, int, int, int] | None = None


class Engine:
    def __init__(self, config: Config, hidhide, outputs: list[Output] | None = None, app_paths: list[str] = (),
                 find=find_guns, reader_factory=None, monitors=list_monitors, vdesk=virtual_desktop,
                 spawn=_spawn_thread, clock=time.monotonic, on_config_changed: Callable[[], None] = lambda: None,
                 key_driver=None, key_reader_factory=None,
                 output_factory: Callable[[str], Output] | None = None):
        if reader_factory is None:
            from gaime.reader import GunReader
            reader_factory = GunReader
        if key_driver is None:
            from gaime.devices import kbd_interface_service
            key_driver = kbd_interface_service
        if key_reader_factory is None:
            from gaime.devices import port_address
            from gaime.winusb_keys import WinUsbKeyReader

            def key_reader_factory(port, on_key):
                return WinUsbKeyReader(port, on_key, port_number=port_address(port))
        self._key_driver = key_driver
        self._key_reader_factory = key_reader_factory
        self.config = config
        self.hidhide = hidhide
        self._output_factory = output_factory or default_output_factory
        if outputs is None:
            outputs = [self._output_factory(s.output) for s in config.slots]
        for s, o in zip(config.slots, outputs):
            self._apply_cursor_mode(s.output, o)
            self._apply_pad_stick(s, o)
        self._slots = [_Slot(o) for o in outputs]
        self.app_paths = list(app_paths)
        self._find = find
        self._reader_factory = reader_factory
        self._monitors = monitors
        self._vdesk = vdesk
        self._spawn = spawn
        self._clock = clock
        self._on_config_changed = on_config_changed
        self._guns: dict[str, _Gun] = {}
        self._lock = threading.RLock()
        self._raw_listener: tuple[RawListener, str | None] | None = None
        self._button_listener: tuple[ButtonListener, str | None] | None = None
        self._released = False
        self._hidden_ids: set[str] = set()
        self._pause_reasons: set[str] = {"user"} if config.cursor_paused else set()  # remembered user pause
        self.hidhide_error: str | None = None

    # lifecycle -----------------------------------------------------------------
    def start(self) -> None:
        try:
            for p in self.app_paths:
                self.hidhide.register_app(p)
            self.hidhide.cloak_on()
        except HidHideError as e:
            self.hidhide_error = str(e)
        self.poll_devices()

    def stop(self) -> None:
        with self._lock:
            for g in self._guns.values():
                if g.reader:
                    g.reader.stop()
                    g.reader = None
                if g.key_reader:
                    g.key_reader.stop()
                    g.key_reader = None
                self._release_gun(g)
            self._release_all_slots()
            for sl in self._slots:
                if hasattr(sl.output, "close"):
                    sl.output.close()

    def _release_all_slots(self) -> None:
        for i in range(len(self._slots)):
            self._release_slot(i)

    def _release_slot(self, slot: int) -> None:
        sl = self._slots[slot]
        if sl.mapper is not None:
            sl.mapper.release_all()

    def _release_gun(self, g: _Gun) -> None:
        """Send 'up' for everything this gun's slot still holds (mouse, keys, joystick buttons)."""
        slot = self.config.slot_for_port(g.info.port_id)
        if slot is not None:
            self._release_slot(slot)
        g.prev_trigger = False
        g.buttons = {name: False for name in INPUTS}
        g.smoother.reset()

    def poll_devices(self) -> None:
        found = {g.port_id: g for g in self._find()}
        new_assignment = False
        with self._lock:
            for port, gun in self._guns.items():
                if port not in found:
                    if gun.reader:
                        gun.reader.stop()
                        gun.reader = None
                        self._release_gun(gun)
                    gun.state = "disconnected"
            to_hide = []
            for port, info in found.items():
                first_seen = self._guns.get(port) is None
                if first_seen:
                    self._guns[port] = _Gun(info)
                self._guns[port].info = info
                # Auto-assign only a gun seen for the first time (so an explicit "None" sticks): into an empty
                # slot 0, or into slot 0 whose remembered gun is absent (the gun was moved to another USB port).
                slot0 = self.config.slots[0].port_id
                if first_seen and self.config.slot_for_port(port) is None and (slot0 is None or slot0 not in found):
                    self._release_slot(0)
                    self._slots[0].mapper = None
                    self.config.slots[0].port_id = port
                    new_assignment = True
                if not self._released and info.touch_instance_id not in self._hidden_ids:
                    to_hide.append(info.touch_instance_id)
        # HidHide CLI is a subprocess (tens of ms): never call it while holding the lock.
        for iid in to_hide:
            try:
                self.hidhide.hide(iid)
                self._hidden_ids.add(iid)
            except HidHideError as e:
                self.hidhide_error = str(e)
        if new_assignment:
            self._on_config_changed()
        self._sync_key_readers(found)
        self._poll_outputs()
        with self._lock:
            for port, info in found.items():
                gun = self._guns[port]
                if self._released:
                    gun.state = "released"
                    continue
                if gun.reader is None or gun.state in ("disconnected", "needs_replug"):
                    if gun.reader:
                        gun.reader.stop()
                    gun.reader = self._reader_factory(info, lambda s, p=port: self._on_sample(p, s),
                                                      lambda st, p=port: self._on_state(p, st))
                    if gun.state != "needs_replug":  # keep the replug hint steady while retrying
                        gun.state = "connecting"
                    gun.reader.start()

    def _poll_outputs(self) -> None:
        """Let outputs that need it (vJoy) re-check their device, but only for slots that have a gun."""
        for i, sl in enumerate(self._slots):
            if self.config.slots[i].port_id is not None and hasattr(sl.output, "poll"):
                try:
                    sl.output.poll()
                except Exception:
                    log.exception("output poll failed (slot %d)", i)

    def _sync_key_readers(self, found: dict) -> None:
        """Read buttons over WinUSB exactly when the gun's keyboard interface uses the WinUSB driver."""
        drivers = {port: self._key_driver(port) for port in found}  # cfgmgr32 calls, outside the lock
        with self._lock:
            for port, gun in self._guns.items():
                drv = drivers.get(port)
                gun.key_driver = drv
                want = port in found and is_winusb(drv)
                if want and (gun.key_reader is None or not gun.key_reader.alive):
                    gun.key_reader = self._key_reader_factory(port, self.on_key)
                    gun.key_reader.start()
                elif not want and gun.key_reader is not None:
                    gun.key_reader.stop()
                    gun.key_reader = None

    def key_driver(self, port: str) -> str | None:
        g = self._guns.get(port)
        return g.key_driver if g else None

    def release_guns(self) -> None:
        with self._lock:
            self._released = True
            guns = list(self._guns.values())
            for gun in guns:
                if gun.reader:
                    gun.reader.stop()
                    gun.reader = None
                self._release_gun(gun)
                gun.state = "released"
        for gun in guns:
            try:
                self.hidhide.unhide(gun.info.touch_instance_id)
                self._hidden_ids.discard(gun.info.touch_instance_id)
            except HidHideError as e:
                self.hidhide_error = str(e)

    @property
    def paused(self) -> bool:
        return bool(self._pause_reasons)

    def set_paused(self, reason: str, on: bool) -> None:
        """Pause aiming only (cursor / vJoy axes); buttons keep working so they can still be bound
        in an emulator. Paused while any reason is set."""
        with self._lock:
            (self._pause_reasons.add if on else self._pause_reasons.discard)(reason)
            remember = reason == "user" and self.config.cursor_paused != on
            if remember:
                self.config.cursor_paused = on
        if remember:
            self._on_config_changed()  # the user's pause survives a restart

    def _moves_cursor(self, slot: int) -> bool:
        return self.config.slots[slot].output == "cursor"

    def _blocked(self, slot: int, name: str) -> bool:
        """While paused: no offscreen shot on the cursor (it moves the cursor off the screen)."""
        if not (self.paused and self._moves_cursor(slot)):
            return False
        a = self.config.slots[slot].mapping.get(name)
        return a is not None and a.kind == "offscreen"

    def toggle_user_pause(self) -> bool:
        """Global hotkey / tray toggle. Returns the new manual-pause state."""
        on = not self.is_paused_by("user")
        self.set_paused("user", on)
        return on

    def is_paused_by(self, reason: str) -> bool:
        return reason in self._pause_reasons

    @property
    def released(self) -> bool:
        return self._released

    def resume_guns(self) -> None:
        with self._lock:
            self._released = False
        self.poll_devices()

    # slots ------------------------------------------------------------------------
    def slot_for_port(self, port: str) -> int | None:
        return self.config.slot_for_port(port)

    def assign(self, slot: int, port: str | None) -> None:
        """Give `port` to `slot` (taking it away from the other slot); None leaves the slot without a gun."""
        with self._lock:
            touched = {slot}
            if port is not None:
                other = self.config.slot_for_port(port)
                if other is not None and other != slot:
                    touched.add(other)
            for i in touched:
                self._release_slot(i)
                self._slots[i].mapper = None
                self._slots[i].screen = None
            if port is not None:
                for i, s in enumerate(self.config.slots):
                    if s.port_id == port:
                        s.port_id = None
            self.config.slots[slot].port_id = port
            for i in touched:
                out = self._slots[i].output
                if self.config.slots[i].port_id is None and hasattr(out, "close"):
                    out.close()  # e.g. give the vJoy device back
            if port is not None and port in self._guns:
                g = self._guns[port]
                g.prev_trigger = g.raw.trigger if g.raw else False  # a held trigger must not click on reassign
        self._poll_outputs()
        self._on_config_changed()

    def set_output(self, slot: int, spec: str) -> None:
        """Give `spec` ("cursor" / "vjoy:N") to `slot`; a slot that had it gets this slot's old output (swap)."""
        with self._lock:
            changes = {slot: spec}
            for i, s in enumerate(self.config.slots):
                if i != slot and s.output == spec:
                    changes[i] = self.config.slots[slot].output
            if self.config.slots[slot].output == spec:
                return
            for i in changes:
                self._release_slot(i)
                sl = self._slots[i]
                sl.mapper, sl.monitor_rect, sl.screen = None, None, None
            for i, new in changes.items():
                sl, p = self._slots[i], self.config.slots[i]
                if hasattr(sl.output, "close"):
                    sl.output.close()  # e.g. give the vJoy device back
                p.mapping = mapping_for_output(p.mapping, p.output, new)
                p.output = new
                sl.output = self._output_factory(new)
                self._apply_cursor_mode(new, sl.output)
                self._apply_pad_stick(p, sl.output)
        self._poll_outputs()
        self._on_config_changed()

    @staticmethod
    def _apply_pad_stick(profile: Profile, output: Output) -> None:
        """Xbox pad options of the tab: which stick aims and whether it aims by position or by speed."""
        if hasattr(output, "set_stick"):
            output.set_stick(profile.pad_stick)
        if hasattr(output, "set_velocity"):
            output.set_velocity(profile.pad_velocity, profile.pad_velocity_scale, profile.pad_deadzone)
        if hasattr(output, "set_gestures"):
            output.set_gestures(profile.pad_gestures, profile.pad_gesture_pct, profile.pad_gesture_ms)
        if hasattr(output, "set_gesture_target"):
            output.set_gesture_target(profile.vjoy_gesture_target if is_vjoy(profile.output)
                                      else profile.pad_gesture_target)

    def set_pad_stick(self, slot: int, side: str) -> None:
        """Which stick of the Xbox pad aims ("left" / "right"); per gun tab, applied at once."""
        with self._lock:
            self.config.slots[slot].pad_stick = side
            self._apply_pad_stick(self.config.slots[slot], self._slots[slot].output)
        self._on_config_changed()

    def set_pad_gestures(self, slot: int, on: bool, threshold_pct: int, window_ms: int | None = None) -> None:
        """Swipe gestures (pad: a fast sweep flicks the other stick; cursor: it taps an arrow); applied at once."""
        with self._lock:
            p = self.config.slots[slot]
            p.pad_gestures, p.pad_gesture_pct = on, threshold_pct
            if window_ms is not None:
                p.pad_gesture_ms = window_ms
            self._apply_pad_stick(p, self._slots[slot].output)
        self._on_config_changed()

    def set_pad_gesture_target(self, slot: int, target: str) -> None:
        """Xbox pad: gestures flick the stick that does not aim ("stick") or press the d-pad ("dpad").
        vJoy: gestures tap the arrow keys ("arrows") or joystick buttons 7-10 ("buttons")."""
        with self._lock:
            p = self.config.slots[slot]
            if is_vjoy(p.output):
                p.vjoy_gesture_target = target
            else:
                p.pad_gesture_target = target
            self._apply_pad_stick(p, self._slots[slot].output)
        self._on_config_changed()

    def set_pad_velocity(self, slot: int, on: bool, scale: float, deadzone: int) -> None:
        """Velocity aiming of the Xbox pad (games where the stick moves the crosshair); applied at once."""
        with self._lock:
            p = self.config.slots[slot]
            p.pad_velocity, p.pad_velocity_scale, p.pad_deadzone = on, scale, deadzone
            self._apply_pad_stick(p, self._slots[slot].output)
        self._on_config_changed()

    def _apply_cursor_mode(self, spec: str, output: Output) -> None:
        if spec == "cursor" and hasattr(output, "set_relative"):
            output.set_relative(self.config.cursor_relative, self.config.relative_scale)

    def set_cursor_mode(self, relative: bool, scale: float) -> None:
        """Absolute or relative moves for the cursor output (whichever tab has it); global setting."""
        with self._lock:
            self.config.cursor_relative, self.config.relative_scale = relative, scale
            for i, p in enumerate(self.config.slots):
                if p.output == "cursor":
                    self._release_slot(i)
                    self._apply_cursor_mode("cursor", self._slots[i].output)
        self._on_config_changed()

    def known_ports(self) -> list[str]:
        ports = list(self._guns)
        for s in self.config.slots:
            if s.port_id and s.port_id not in ports:
                ports.append(s.port_id)
        return ports

    def slot_state(self, slot: int) -> str:
        port = self.config.slots[slot].port_id
        if port is None:
            return "unassigned"
        g = self._guns.get(port)
        return g.state if g else "disconnected"

    def monitor_for(self, slot: int) -> tuple[Monitor, bool]:
        """The shared game monitor (all tabs), falling back to the primary if it is gone or changed."""
        return resolve_monitor(self.config.game_monitor, self._monitors())

    def calibration_stale(self, slot: int) -> bool:
        if self.config.slots[slot].calibration is None:
            return False
        return self.monitor_for(slot)[1]

    def apply_profile_file(self, slot: int, loaded, pads_available: bool) -> dict:
        """Apply a loaded profile file (gaime.profile_file) to `slot` at once: output kind first (swapping with the
        other tab like a manual choice), then the mapping panel and the aiming options.
        Returns {"output", "pad_missing", "dropped"} for the tab to report."""
        from gaime import profile_file
        with self._lock:
            spec = profile_file.pick_output(loaded.kind, slot, self.config.slots, pads_available)
        if spec is not None and spec != self.config.slots[slot].output:
            self.set_output(slot, spec)
        with self._lock:
            p = self.config.slots[slot]
            fields, dropped = profile_file.resolve(loaded, p.output, slot)
            for k, v in fields.items():
                setattr(p, k, v)
            self._release_slot(slot)
            sl = self._slots[slot]
            sl.mapper, sl.monitor_rect = None, None
            self._apply_pad_stick(p, sl.output)  # smoothing is read from the profile on every sample
        if self.config.slots[slot].output == "cursor" and loaded.cursor_relative is not None:
            self.set_cursor_mode(loaded.cursor_relative, loaded.relative_scale)
        self._on_config_changed()
        return {"output": self.config.slots[slot].output, "pad_missing": spec is None, "dropped": dropped}

    def profile_changed(self, slot: int) -> None:
        with self._lock:
            self._release_slot(slot)
            self._slots[slot].mapper = None
            self._slots[slot].monitor_rect = None
        self._on_config_changed()

    def mapper_for(self, slot: int) -> Mapper:
        with self._lock:
            sl = self._slots[slot]
            if sl.mapper is None:
                mon, _ = self.monitor_for(slot)
                sl.mapper = Mapper(self.config.slots[slot], sl.output,
                                   begin_offscreen=lambda: setattr(sl, "offscreen", True),
                                   end_offscreen=lambda: setattr(sl, "offscreen", False),
                                   offscreen_point=(mon.x, mon.y),
                                   toggle_pause=self.toggle_user_pause)
            return sl.mapper

    # input ---------------------------------------------------------------------
    @property
    def calibrating(self) -> bool:
        """A calibration window is collecting samples (only one calibration at a time)."""
        return self._raw_listener is not None

    def set_button_listener(self, cb: ButtonListener | None, port: str | None = None) -> None:
        """While set, buttons of `port` (all guns if None) go only to `cb(port, button, down)` (calibration)."""
        self._button_listener = (cb, port) if cb is not None else None

    def set_raw_listener(self, cb: RawListener | None, port: str | None = None) -> None:
        """While set, samples of `port` (all guns if None) go only to `cb` and produce no output."""
        if cb is not None:
            with self._lock:
                for p, g in self._guns.items():
                    if port is None or p == port:
                        self._release_gun(g)
        self._raw_listener = (cb, port) if cb is not None else None

    @staticmethod
    def _listener_for(entry, port: str):
        if entry is None:
            return None
        cb, only = entry
        return cb if only is None or only == port else None

    def _on_state(self, port: str, state: str) -> None:
        with self._lock:
            g = self._guns.get(port)
            if g:
                g.state = state
                if state in ("disconnected", "needs_replug"):
                    self._release_gun(g)

    def _dispatch(self, slot: int, name: str, down: bool) -> None:
        m = self.mapper_for(slot)
        if m.is_offscreen(name):
            if down:
                self._spawn(lambda: m.on_input(name, down))
        else:
            m.on_input(name, down)

    def _to_screen(self, slot: int, x: int, y: int) -> tuple[float, float, Monitor]:
        p = self.config.slots[slot]
        mon, stale = self.monitor_for(slot)
        if p.calibration and not stale:
            px, py = apply_homography(p.calibration, x, y)
        else:
            px, py = mon.x + x * mon.w / RAW_MAX, mon.y + y * mon.h / RAW_MAX
        px = min(max(px, mon.x), mon.x + mon.w - 1)
        py = min(max(py, mon.y), mon.y + mon.h - 1)
        return px, py, mon

    def _on_sample(self, port: str, s: TouchSample) -> None:
        g = self._guns.get(port)
        if g is None:
            return
        g.raw = s
        listener = self._listener_for(self._raw_listener, port)
        if listener is not None:
            listener(self._clock(), s.x, s.y, s.trigger)
            g.prev_trigger = s.trigger
            return
        with self._lock:
            self._route_sample(port, g, s)

    def _route_sample(self, port: str, g: _Gun, s: TouchSample) -> None:
        slot = self.config.slot_for_port(port)
        if slot is None:
            return
        sl = self._slots[slot]
        # (10000, 10000) is the camera falling asleep (~20 s still), outside the gun's normal 99-9900 range:
        # it would park the cursor in the bottom-right corner, so the aim stays where it was
        asleep = s.x == RAW_MAX and s.y == RAW_MAX
        profile = self.config.slots[slot]
        # pause freezes aiming (cursor, vJoy X/Y, pad stick), but on vJoy / pad the gestures keep working, so they
        # can be bound in an emulator without the aim being bound too; the cursor's pause gives the mouse back
        gestures_only = self.paused and is_joystick(profile.output) and hasattr(sl.output, "feed_gestures")
        if not sl.offscreen and (not self.paused or gestures_only) and not asleep:
            x, y = s.x, s.y
            if profile.smoothing:
                g.smoother.strength = profile.smoothing_strength
                x, y = g.smoother.add(self._clock(), x, y)
            else:
                g.smoother.reset()
            px, py, mon = self._to_screen(slot, x, y)
            rect = (mon.x, mon.y, mon.w, mon.h)
            if rect != sl.monitor_rect:
                sl.monitor_rect = rect
                sl.output.set_monitor(rect)
            if gestures_only:
                sl.output.feed_gestures(px, py)
            else:
                sl.screen = (px, py)
                sl.output.move(px, py)
        else:
            g.smoother.reset()  # after a pause / offscreen shot / camera sleep, start from the new position
        if s.trigger != g.prev_trigger:
            g.prev_trigger = s.trigger
            g.buttons["TRIGGER"] = s.trigger
            if not self._blocked(slot, "TRIGGER"):
                self._dispatch(slot, "TRIGGER", s.trigger)

    def on_key(self, port: str, button: str, down: bool) -> None:
        g = self._guns.get(port)
        if g is None or g.buttons.get(button) == down:  # ignore keyboard auto-repeat
            return
        g.buttons[button] = down
        listener = self._listener_for(self._button_listener, port)
        if listener is not None:
            listener(port, button, down)
            return
        if self._listener_for(self._raw_listener, port) is not None:
            return
        with self._lock:
            slot = self.config.slot_for_port(port)
            if slot is None:
                return
            if self._blocked(slot, button):
                return
            self._dispatch(slot, button, down)

    # status for UI ---------------------------------------------------------------
    def status(self) -> dict[str, str]:
        with self._lock:
            return {port: g.state for port, g in self._guns.items()}

    def last_raw(self, port: str) -> TouchSample | None:
        g = self._guns.get(port)
        return g.raw if g else None

    def last_screen(self, slot: int) -> tuple[float, float] | None:
        return self._slots[slot].screen

    def buttons(self, port: str) -> dict[str, bool]:
        g = self._guns.get(port)
        return dict(g.buttons) if g else {}

    def output(self, slot: int) -> Output:
        return self._slots[slot].output
