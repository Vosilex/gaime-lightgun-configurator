import threading
import time
from typing import Callable

from gaime.calibration import apply_homography
from gaime.config import Config, Profile
from gaime.constants import INPUTS, RAW_MAX
from gaime.devices import GunInfo, find_guns
from gaime.geometry import Monitor, list_monitors, resolve_monitor, virtual_desktop
from gaime.hidhide import HidHideError
from gaime.mapping import Mapper, Output
from gaime.report import TouchSample
from gaime.winusb_keys import is_winusb

RawListener = Callable[[float, int, int, bool], None]


def _spawn_thread(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, daemon=True).start()


class _Gun:
    def __init__(self, info: GunInfo):
        self.info = info
        self.reader = None
        self.state = "disconnected"
        self.prev_trigger = False
        self.raw: TouchSample | None = None
        self.screen: tuple[float, float] | None = None
        self.buttons = {name: False for name in INPUTS}
        self.mapper: Mapper | None = None
        self.offscreen = False
        self.key_driver: str | None = None
        self.key_reader = None


class Engine:
    def __init__(self, config: Config, hidhide, output: Output, app_paths: list[str] = (),
                 find=find_guns, reader_factory=None, monitors=list_monitors, vdesk=virtual_desktop,
                 spawn=_spawn_thread, clock=time.monotonic, on_config_changed: Callable[[], None] = lambda: None,
                 key_driver=None, key_reader_factory=None):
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
        self.output = output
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
        self._raw_listener: RawListener | None = None
        self._button_listener: Callable[[str, str, bool], None] | None = None
        self._released = False
        self._hidden_ids: set[str] = set()
        self._pause_reasons: set[str] = set()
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
                self._release_outputs(g)

    def _release_outputs(self, g: "_Gun") -> None:
        """Send 'up' for everything this gun still holds down (mouse buttons, keys)."""
        if g.mapper is not None:
            g.mapper.release_all()
        g.prev_trigger = False
        g.buttons = {name: False for name in INPUTS}

    def poll_devices(self) -> None:
        found = {g.port_id: g for g in self._find()}
        new_profile = False
        with self._lock:
            for port, gun in self._guns.items():
                if port not in found:
                    if gun.reader:
                        gun.reader.stop()
                        gun.reader = None
                        self._release_outputs(gun)
                    gun.state = "disconnected"
            to_hide = []
            for port, info in found.items():
                if self._guns.get(port) is None:
                    self._guns[port] = _Gun(info)
                self._guns[port].info = info
                if self.config.slot_for_port(port) is None and self.config.slots[0].port_id is None:
                    self.config.slots[0].port_id = port  # auto-assign only into an empty slot 0
                    new_profile = True
                if not self._released and info.touch_instance_id not in self._hidden_ids:
                    to_hide.append(info.touch_instance_id)
        # HidHide CLI is a subprocess (tens of ms): never call it while holding the lock.
        for iid in to_hide:
            try:
                self.hidhide.hide(iid)
                self._hidden_ids.add(iid)
            except HidHideError as e:
                self.hidhide_error = str(e)
        if new_profile:
            self._on_config_changed()
        self._sync_key_readers(found)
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
                self._release_outputs(gun)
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
        """Pause cursor/click/key output (reading continues). Paused while any reason is set."""
        with self._lock:
            was = self.paused
            (self._pause_reasons.add if on else self._pause_reasons.discard)(reason)
            if self.paused and not was:
                for g in self._guns.values():
                    held_trigger = g.prev_trigger
                    self._release_outputs(g)
                    g.prev_trigger = held_trigger  # a trigger held through resume must not click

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

    # profiles ------------------------------------------------------------------
    def _profile(self, port: str) -> Profile | None:
        slot = self.config.slot_for_port(port)
        return None if slot is None else self.config.slots[slot]

    def active_port(self) -> str | None:
        with self._lock:
            for port, g in self._guns.items():
                if g.state == "active":
                    return port
            return next(iter(self._guns), None)

    def monitor_for(self, port: str) -> tuple[Monitor, bool]:
        p = self._profile(port)
        return resolve_monitor(p.monitor if p else None, self._monitors())

    def calibration_stale(self, port: str) -> bool:
        p = self._profile(port)
        if p is None or p.calibration is None:
            return False
        return self.monitor_for(port)[1]

    def profile_changed(self, port: str) -> None:
        with self._lock:
            g = self._guns.get(port)
            if g:
                self._release_outputs(g)
                g.mapper = None
        self._on_config_changed()

    def mapper_for(self, port: str) -> Mapper:
        with self._lock:
            g = self._guns[port]
            if g.mapper is None:
                mon, _ = self.monitor_for(port)
                g.mapper = Mapper(self._profile(port) or Profile(port), self.output,
                                  begin_offscreen=lambda: setattr(g, "offscreen", True),
                                  end_offscreen=lambda: setattr(g, "offscreen", False),
                                  offscreen_point=(mon.x, mon.y),
                                  toggle_pause=self.toggle_user_pause)
            return g.mapper

    # input ---------------------------------------------------------------------
    def set_button_listener(self, cb: Callable[[str, str, bool], None] | None) -> None:
        """While set, gun buttons go only to `cb(port, button, down)` (calibration), never to the mapping."""
        self._button_listener = cb

    def set_raw_listener(self, cb: RawListener | None) -> None:
        if cb is not None:
            with self._lock:
                for g in self._guns.values():
                    self._release_outputs(g)
        self._raw_listener = cb

    def _on_state(self, port: str, state: str) -> None:
        with self._lock:
            g = self._guns.get(port)
            if g:
                g.state = state
                if state in ("disconnected", "needs_replug"):
                    self._release_outputs(g)

    def _dispatch(self, port: str, name: str, down: bool) -> None:
        m = self.mapper_for(port)
        if m.is_offscreen(name):
            if down:
                self._spawn(lambda: m.on_input(name, down))
        else:
            m.on_input(name, down)

    def _to_screen(self, port: str, x: int, y: int) -> tuple[float, float]:
        p = self._profile(port) or Profile(port)
        mon, stale = self.monitor_for(port)
        if p.calibration and not stale:
            px, py = apply_homography(p.calibration, x, y)
        else:
            px, py = mon.x + x * mon.w / RAW_MAX, mon.y + y * mon.h / RAW_MAX
        px = min(max(px, mon.x), mon.x + mon.w - 1)
        py = min(max(py, mon.y), mon.y + mon.h - 1)
        return px, py

    def _on_sample(self, port: str, s: TouchSample) -> None:
        g = self._guns.get(port)
        if g is None:
            return
        g.raw = s
        listener = self._raw_listener
        if listener is not None:
            listener(self._clock(), s.x, s.y, s.trigger)
            g.prev_trigger = s.trigger
            return
        if port != self.active_port():
            return
        if self.paused:
            edge = s.trigger != g.prev_trigger
            g.prev_trigger = s.trigger
            g.buttons["TRIGGER"] = s.trigger
            if edge and self.mapper_for(port).is_pause("TRIGGER"):  # the pause button must work while paused
                self._dispatch(port, "TRIGGER", s.trigger)
            return
        if not g.offscreen:
            g.screen = self._to_screen(port, s.x, s.y)
            self.output.move(*g.screen)
        if s.trigger != g.prev_trigger:
            g.prev_trigger = s.trigger
            g.buttons["TRIGGER"] = s.trigger
            self._dispatch(port, "TRIGGER", s.trigger)

    def on_key(self, port: str, button: str, down: bool) -> None:
        g = self._guns.get(port)
        if g is None or g.buttons.get(button) == down:  # ignore keyboard auto-repeat
            return
        g.buttons[button] = down
        listener = self._button_listener
        if listener is not None:
            listener(port, button, down)
            return
        if self._raw_listener is not None or port != self.active_port():
            return
        if self.paused and not self.mapper_for(port).is_pause(button):
            return
        self._dispatch(port, button, down)

    # status for UI ---------------------------------------------------------------
    def status(self) -> dict[str, str]:
        with self._lock:
            return {port: g.state for port, g in self._guns.items()}

    def last_raw(self, port: str) -> TouchSample | None:
        g = self._guns.get(port)
        return g.raw if g else None

    def last_screen(self, port: str) -> tuple[float, float] | None:
        g = self._guns.get(port)
        return g.screen if g else None

    def buttons(self, port: str) -> dict[str, bool]:
        g = self._guns.get(port)
        return dict(g.buttons) if g else {}
