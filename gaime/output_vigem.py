"""Joystick output through ViGEmBus: a virtual Xbox 360 pad (aim -> right or left stick, buttons -> pad buttons).

Uses the `vgamepad` library and its bundled ViGEmClient.dll. Importing vgamepad connects to the ViGEmBus
driver once and keeps that connection until the program ends. Using it after the driver was uninstalled can crash
Windows (blue screen), so the bus is checked read-only (gaime.vigem_bus) before vgamepad is imported and on every
poll; once a bus vgamepad connected to has disappeared, vgamepad is never touched again until a restart.
The pad exists only while a gun tab uses it: it is plugged on poll() and unplugged on close().

Two aiming modes: position (the stick covers the screen, for emulators with lightgun support) and velocity
(the stick deflection follows how fast the aim point moves, for games where the stick moves the crosshair).
"""
import logging
import threading
import time

from gaime.pad_gesture import FLICK_S, WINDOW_DEFAULT_MS, SwipeDetector
from gaime.pad_velocity import VelocityStick
from gaime.vigem_bus import bus_paths

log = logging.getLogger(__name__)

AXIS_MIN, AXIS_MAX = -32768, 32767
TRIGGER_FULL = 255
RELOAD_BUTTON = "Y"  # "offscreen shot" on a pad: bind it to the emulator's Reload input
RETRY_S = 5.0  # how often a missing bus is checked again
TICK_S = 0.01  # velocity aiming: the stick is recomputed every 10 ms
_FLICK = {"up": (0, AXIS_MAX), "down": (0, AXIS_MIN), "left": (AXIS_MIN, 0), "right": (AXIS_MAX, 0)}
_DPAD = {"up": "UP", "down": "DOWN", "left": "LEFT", "right": "RIGHT"}
GESTURE_TARGETS = ("stick", "dpad")  # the stick that does not aim, or the d-pad
_BUTTON_FLAGS = {"A": "A", "B": "B", "X": "X", "Y": "Y", "LB": "LEFT_SHOULDER", "RB": "RIGHT_SHOULDER",
                 "BACK": "BACK", "START": "START", "LS": "LEFT_THUMB", "RS": "RIGHT_THUMB",
                 "UP": "DPAD_UP", "DOWN": "DPAD_DOWN", "LEFT": "DPAD_LEFT", "RIGHT": "DPAD_RIGHT"}


_connected: frozenset[str] | None = None  # the buses present when vgamepad connected (it connects once)
_stale = False  # a bus vgamepad connected to has disappeared: its connection is dead until a restart


def bus_state() -> str:
    """"ok", "missing" (no bus) or "stale" (the driver was removed after vgamepad connected: restart needed)."""
    global _stale
    paths = bus_paths()
    if _connected is not None and _connected - paths:
        _stale = True
    if _stale:
        return "stale"
    return "ok" if paths else "missing"


def load_vgamepad():
    """The vgamepad module (connected to ViGEmBus), or None when the bus or the library is missing."""
    global _connected
    if bus_state() != "ok":
        return None  # never import (connect) without a bus, never use a connection to a removed one
    paths = bus_paths()
    try:
        import vgamepad
    except Exception:  # noqa: BLE001 - the library raises RuntimeError/OSError/ImportError when the bus is missing
        return None
    if _connected is None:
        _connected = paths
    return vgamepad


def vigem_available(loader=None) -> bool:
    if loader is not None:
        return loader() is not None
    return bus_state() == "ok" and load_vgamepad() is not None


class X360Output:
    offscreen_needs_move = False  # the stick covers exactly the screen: offscreen = a dedicated button

    def __init__(self, pad_id: int = 1, loader=None, send=None, clock=time.monotonic, ticker: bool = True, bus=None):
        self.pad_id = pad_id  # our numbering ("Pad Xbox N"), not the XInput user index
        self._loader = loader
        self._bus = bus  # bus_state, replaceable in tests
        self._send = send
        self._clock = clock
        self._ticker = ticker  # tests drive tick() themselves
        self._lib = None
        self._pad = None
        self._status = "free"  # not used yet (slot without a gun) — poll() decides the real status
        self._retry_at = 0.0
        self._rect = (0, 0, 1, 1)
        self.stick = "right"  # the stick that aims; the engine sets the tab's choice
        self.velocity: VelocityStick | None = None  # velocity aiming on
        self.gestures: SwipeDetector | None = None  # swipe gestures on (they flick the other stick)
        self._flick_until: float | None = None
        self.gesture_target = "stick"
        self._flicked: tuple[str, str] | None = None  # ("stick", side) or ("dpad", button) held by a gesture
        self._lock = threading.RLock()  # gun threads (buttons, turbo) and the velocity ticker share the pad
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_stick = (0, 0)

    # status ----------------------------------------------------------------------------------
    def status(self) -> str:
        return self._status

    def _bus_state(self) -> str:
        return (self._bus or bus_state)()

    def _drop_pad(self, status: str) -> None:
        """The bus is gone: forget the pad without calling the driver (a call could crash Windows)."""
        with self._lock:
            self._pad, self._lib, self._status = None, None, status
            self._flick_until, self._flicked, self._last_stick = None, None, (0, 0)
        self._sync_ticker()

    def poll(self) -> None:
        """Plug the virtual pad if it is not plugged yet (the bus may have been installed meanwhile); every second,
        check the bus is still there."""
        state = self._bus_state()
        if state != "ok":
            status = "restart_needed" if state == "stale" else "not_installed"
            if self._pad is not None:
                log.warning("ViGEmBus %s: pad %d dropped without touching the driver", state, self.pad_id)
            if self._pad is not None or self._status != status:
                self._drop_pad(status)
            return
        if self._pad is not None:
            return
        if self._status == "not_installed" and self._clock() < self._retry_at:
            return
        try:
            self._lib = self._lib or (self._loader or load_vgamepad)()
            if self._lib is None:
                raise RuntimeError("ViGEmBus not available")
            pad = self._lib.VX360Gamepad()
            pad.reset()
            pad.update()
        except Exception:  # noqa: BLE001 - vgamepad raises RuntimeError on bus errors
            log.info("ViGEm pad %d not available", self.pad_id, exc_info=True)
            self._status, self._retry_at = "not_installed", self._clock() + RETRY_S
            return
        with self._lock:
            self._pad, self._status, self._last_stick = pad, "ok", (0, 0)
        self._sync_ticker()

    def _send_update(self) -> None:
        try:
            self._pad.update()
        except Exception:  # noqa: BLE001 - bus gone (driver removed): plug again on the next poll
            log.warning("ViGEm pad %d update failed", self.pad_id, exc_info=True)
            self._pad, self._status = None, "not_installed"

    # velocity aiming ---------------------------------------------------------------------------
    def set_velocity(self, on: bool, scale: float, deadzone_pct: int) -> None:
        """Velocity aiming on/off with its sensitivity and the game's deadzone (%)."""
        with self._lock:
            if on:
                if self.velocity is None:
                    self.velocity = VelocityStick()
                    self._set_stick_value(0, 0)  # leave the screen position: still gun = centred stick
                self.velocity.scale, self.velocity.deadzone = scale, deadzone_pct / 100
            elif self.velocity is not None:
                self.velocity = None
                self._set_stick_value(0, 0)
        self._sync_ticker()

    def set_gestures(self, on: bool, threshold_pct: int, window_ms: int = WINDOW_DEFAULT_MS) -> None:
        """Swipe gestures on/off: a fast sweep of the gun flicks the other stick in its direction."""
        with self._lock:
            if on:
                if self.gestures is None:
                    self.gestures = SwipeDetector()
                self.gestures.threshold, self.gestures.window = threshold_pct / 100, window_ms / 1000
            elif self.gestures is not None:
                self.gestures = None
                self._release_flick()
        self._sync_ticker()

    def set_gesture_target(self, target: str) -> None:
        """Where a gesture goes: "stick" (the stick that does not aim) or "dpad"."""
        if target not in GESTURE_TARGETS:
            return
        with self._lock:
            if target != self.gesture_target:
                self._release_flick()
                self.gesture_target = target

    def _other_side(self) -> str:
        return "left" if self.stick == "right" else "right"

    def _flick(self, direction: str) -> None:
        if self._pad is None:
            return
        self._release_flick()
        if self.gesture_target == "dpad":
            self._flicked = ("dpad", _DPAD[direction])
            self.pad_button(_DPAD[direction], True)
        else:
            self._flicked = ("stick", self._other_side())
            self._stick(self._other_side())(*_FLICK[direction])
            self._send_update()
        self._flick_until = self._clock() + FLICK_S

    def _release_flick(self) -> None:
        if self._flick_until is None:
            return
        self._flick_until = None
        flicked, self._flicked = self._flicked, None
        if self._pad is None or flicked is None:
            return
        kind, what = flicked
        if kind == "dpad":
            self.pad_button(what, False)
        else:
            self._stick(what)(0, 0)
            self._send_update()

    def _sync_ticker(self) -> None:
        """Run the 10 ms ticker exactly while the pad is plugged and velocity aiming or gestures are on."""
        want = self._ticker and self._pad is not None and (self.velocity is not None or self.gestures is not None)
        if want and self._thread is None:
            self._stop.clear()
            self._thread = threading.Thread(target=self._tick_loop, daemon=True, name=f"ViGEm pad {self.pad_id}")
            self._thread.start()
        elif not want and self._thread is not None:
            self._stop.set()
            if self._thread is not threading.current_thread():
                self._thread.join(timeout=1)
            self._thread = None

    def _tick_loop(self) -> None:
        while not self._stop.wait(TICK_S):
            try:
                self.tick()
            except Exception:  # noqa: BLE001 - keep the ticker alive
                log.exception("ViGEm velocity tick failed")

    def tick(self) -> None:
        """Every 10 ms: end a finished gesture flick; velocity aiming: move the aim stick towards the gun."""
        with self._lock:
            if self._flick_until is not None and self._clock() >= self._flick_until:
                self._release_flick()
            if self._pad is None or self.velocity is None:
                return
            dx, dy = self.velocity.deflection(self._clock())
            self._set_stick_value(round(dx * AXIS_MAX), round(dy * AXIS_MAX))

    def _set_stick_value(self, x: int, y: int) -> None:
        if self._pad is None or (x, y) == self._last_stick:
            return
        self._last_stick = (x, y)
        self._stick(self.stick)(x, y)
        self._send_update()

    # Output protocol ----------------------------------------------------------------------------
    def set_monitor(self, rect: tuple[int, int, int, int]) -> None:
        self._rect = tuple(rect)

    @staticmethod
    def _axis(p: float, origin: int, size: int) -> int:
        f = min(max((p - origin) / max(size - 1, 1), 0.0), 1.0)
        return round(AXIS_MIN + f * (AXIS_MAX - AXIS_MIN))

    def _stick(self, side: str):
        return self._pad.left_joystick if side == "left" else self._pad.right_joystick

    def set_stick(self, side: str) -> None:
        """Aim with the "left" or "right" stick; the stick that stops aiming goes back to the centre."""
        if side not in ("left", "right") or side == self.stick:
            return
        with self._lock:
            self._release_flick()
            old, self.stick = self.stick, side
            if self._pad is not None:
                self._stick(old)(0, 0)
                self._last_stick = (0, 0)
                self._send_update()

    def _gesture_point(self, px: float, py: float) -> None:
        if self.gestures is not None:
            self.gestures.set_screen(self._rect[2], self._rect[3])
            direction = self.gestures.add(self._clock(), px, py)
            if direction:
                self._flick(direction)

    def feed_gestures(self, px: float, py: float) -> None:
        """Gestures only, the aiming stick stays still (pause)."""
        with self._lock:
            if self._pad is not None:
                self._gesture_point(px, py)

    def move(self, px: float, py: float) -> None:
        with self._lock:
            if self._pad is None:
                return
            x, y, w, h = self._rect
            self._gesture_point(px, py)
            if self.velocity is not None:  # the ticker turns the movement into stick deflection
                self.velocity.set_screen(w, h)
                self.velocity.add(self._clock(), px, py)
                return
            # stick up is positive: the top of the screen is +32767
            self._set_stick_value(self._axis(px, x, w), AXIS_MAX + AXIS_MIN - self._axis(py, y, h))

    def pad_button(self, name: str, down: bool) -> None:
        with self._lock:
            if self._pad is None:
                return
            if name in ("LT", "RT"):
                (self._pad.left_trigger if name == "LT" else self._pad.right_trigger)(TRIGGER_FULL if down else 0)
            elif name in _BUTTON_FLAGS:
                flag = getattr(self._lib.XUSB_BUTTON, "XUSB_GAMEPAD_" + _BUTTON_FLAGS[name])
                (self._pad.press_button if down else self._pad.release_button)(flag)
            else:
                return
            self._send_update()

    def offscreen_fire(self, down: bool) -> None:
        self.pad_button(RELOAD_BUTTON, down)

    def _sender(self):
        if self._send is None:
            from gaime.output_cursor import CursorOutput
            self._send = CursorOutput()
        return self._send

    def mouse(self, button: str, down: bool) -> None:
        self._sender().mouse(button, down)

    def key(self, vk: int, down: bool) -> None:
        self._sender().key(vk, down)

    def close(self) -> None:
        """Release everything and unplug the pad (slot left without a gun, output changed, app exit)."""
        state = self._bus_state() if self._pad is not None else "ok"
        if state != "ok":
            self._drop_pad("restart_needed" if state == "stale" else "not_installed")
        with self._lock:
            if self._pad is not None:
                try:
                    self._pad.reset()
                    self._pad.update()
                except Exception:  # noqa: BLE001
                    log.warning("ViGEm pad %d reset failed", self.pad_id, exc_info=True)
            self._pad = None  # vgamepad unplugs the pad when the object is freed
            self._last_stick = (0, 0)
            self._flick_until = None
            if self.velocity is not None:
                self.velocity.reset()
            if self.gestures is not None:
                self.gestures.reset()
            if self._status == "ok":
                self._status = "free"
        self._sync_ticker()
