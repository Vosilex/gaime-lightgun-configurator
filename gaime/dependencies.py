"""Other people's programs and drivers GAIME Lightgun uses, and whether each is installed (read-only checks)."""
from dataclasses import dataclass
from typing import Callable

from gaime.winusb_keys import is_winusb

OK, MISSING, RESTART, UNKNOWN, PARTIAL = "ok", "missing", "restart", "unknown", "partial"

# Download pages, the same as in the README (WinUSB is installed with Zadig)
LINKS = {
    "hidhide": "https://github.com/nefarius/HidHide/releases",
    "winusb": "https://zadig.akeo.ie/",
    "vjoy": "https://github.com/jshafer817/vJoy/releases",
    "vigem": "https://github.com/nefarius/ViGEmBus/releases",
}


@dataclass(frozen=True)
class Dependency:
    key: str  # i18n: dep.<key>.name / dep.<key>.what
    need: str  # "required" / "recommended" / "optional"
    state: str  # OK / MISSING / RESTART (removed while running) / UNKNOWN (no gun to check) / PARTIAL
    info: tuple = ()  # vJoy: the enabled device numbers; WinUSB: (slot, button driver) of each connected gun


def _hidhide_installed(engine) -> bool:
    hidhide = getattr(engine, "hidhide", None)
    if hidhide is None:
        from gaime.hidhide import HidHide
        hidhide = HidHide()
    return hidhide.is_installed()


def _vigem_state() -> str:
    from gaime.output_vigem import bus_state  # reads the device list only: never connects to the bus
    return {"ok": OK, "stale": RESTART}.get(bus_state(), MISSING)


def _vjoy_devices() -> list[int] | None:
    """The enabled vJoy devices, or None when vJoy is not installed."""
    from gaime.output_vjoy import existing_devices, load_vjoy
    dll = load_vjoy()
    return None if dll is None else existing_devices(dll)


def gun_drivers(engine) -> list[tuple[int, str | None]]:
    """(slot, button driver) of every connected gun."""
    out = []
    for slot in range(len(engine.config.slots)):
        port = engine.config.slots[slot].port_id
        if port and engine.slot_state(slot) not in ("unassigned", "disconnected"):
            out.append((slot, engine.key_driver(port)))
    return out


def check(engine=None, hidhide_installed: Callable[[], bool] | None = None, vigem_state: Callable[[], str] | None = None,
          vjoy_devices: Callable[[], list[int] | None] | None = None) -> list[Dependency]:
    hidhide = (hidhide_installed or (lambda: _hidhide_installed(engine)))()
    vigem = (vigem_state or _vigem_state)()
    vjoy = (vjoy_devices or _vjoy_devices)()
    drivers = gun_drivers(engine) if engine is not None else []
    if not drivers:
        winusb = UNKNOWN
    else:
        n = sum(1 for _s, d in drivers if is_winusb(d))
        winusb = OK if n == len(drivers) else (MISSING if n == 0 else PARTIAL)
    return [
        Dependency("hidhide", "required", OK if hidhide else MISSING),
        Dependency("winusb", "recommended", winusb, tuple(drivers)),
        Dependency("vjoy", "optional", MISSING if vjoy is None else OK, tuple(vjoy or ())),
        Dependency("vigem", "optional", vigem),
    ]
