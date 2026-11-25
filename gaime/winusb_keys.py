"""Gun buttons read straight from the keyboard interface (MI_00) when it uses the WinUSB driver.

Windows then no longer sees the gun's Space/B/C/Q, so only mapped actions reach the system.
Read-only: the interface is claimed and its interrupt IN endpoint read; nothing is sent to the gun
(no SET_CONFIGURATION, no SET_REPORT, no writes to EP 0x01).
"""
import logging
import threading
from typing import Callable

from gaime.constants import PID, VID

log = logging.getLogger(__name__)

HID_USAGE_BUTTONS = {0x2C: "A", 0x05: "B", 0x06: "COIN", 0x14: "PAUSE"}  # Space, b, c, q
KBD_INTERFACE = 0
EP_IN = 0x81
ERROR_ROLLOVER = 0x01


def is_winusb(service: str | None) -> bool:
    return bool(service) and service.lower() == "winusb"


def boot_report_changes(held: set[str], report: bytes) -> tuple[set[str], list[tuple[str, bool]]]:
    """8-byte boot keyboard report -> (buttons now held, [(button, down), ...])."""
    if len(report) < 3:
        return held, []
    codes = report[2:8]
    if ERROR_ROLLOVER in codes:
        return held, []
    now = {HID_USAGE_BUTTONS[c] for c in codes if c in HID_USAGE_BUTTONS}
    events = [(b, False) for b in sorted(held - now)] + [(b, True) for b in sorted(now - held)]
    return now, events


class WinUsbKeyReader:
    """One gun's buttons over libusb. `alive` turns False when the reader stops (unplug, error)."""

    def __init__(self, port_id: str, on_key: Callable[[str, str, bool], None], port_number: int | None = None):
        self.port_id = port_id
        self._on_key = on_key
        self._port_number = port_number
        self._stop = threading.Event()
        self.alive = True
        self._thread = threading.Thread(target=self._run, daemon=True, name=f"WinUsbKeys {port_id}")

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _open(self, ctx):
        for dev in ctx.getDeviceIterator(skip_on_error=True):
            if dev.getVendorID() != VID or dev.getProductID() != PID:
                continue
            if self._port_number is not None and dev.getPortNumberList()[-1:] != [self._port_number]:
                continue
            return dev.open()
        return None

    def _run(self) -> None:
        import usb1
        held: set[str] = set()
        try:
            with usb1.USBContext() as ctx:
                handle = self._open(ctx)
                if handle is None:
                    return
                try:
                    handle.claimInterface(KBD_INTERFACE)
                    while not self._stop.is_set():
                        try:
                            data = handle.interruptRead(EP_IN, 8, timeout=200)
                        except usb1.USBErrorTimeout:
                            continue
                        held, events = boot_report_changes(held, bytes(data))
                        for button, down in events:
                            try:
                                self._on_key(self.port_id, button, down)
                            except Exception:
                                log.exception("key handler failed")
                finally:
                    for button in sorted(held):  # never leave a mapped key held
                        try:
                            self._on_key(self.port_id, button, False)
                        except Exception:
                            pass
                    try:
                        handle.releaseInterface(KBD_INTERFACE)
                    except usb1.USBError:
                        pass
                    handle.close()
        except Exception:
            log.exception("WinUSB key reader stopped")
        finally:
            self.alive = False
