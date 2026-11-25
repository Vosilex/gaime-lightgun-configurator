import logging
import threading
from typing import Callable

import hid

from gaime.devices import GunInfo
from gaime.report import TouchSample, parse_touch

log = logging.getLogger(__name__)


class GunReader:
    """Reads the gun's touch interface (MI_01). Read-only: never writes to the device."""

    def __init__(self, info: GunInfo, on_sample: Callable[[TouchSample], None],
                 on_state: Callable[[str], None], open_device=hid.device):
        self.info = info
        self._on_sample = on_sample
        self._on_state = on_state
        self._open_device = open_device
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True, name=f"GunReader {info.port_id}")

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        dev = self._open_device()
        try:
            dev.open_path(self.info.touch_path)
        except OSError:
            self._on_state("needs_replug")
            return
        read_ok = False
        try:
            while not self._stop.is_set():
                try:
                    r = dev.read(64, 200)
                except OSError:
                    # A read error on the very first read means Windows still owns the device.
                    self._on_state("disconnected" if read_ok else "needs_replug")
                    return
                if not read_ok:
                    read_ok = True
                    self._on_state("active")
                s = parse_touch(r) if r else None
                if s is not None:
                    try:
                        self._on_sample(s)
                    except Exception:  # a bad sample must never stop the gun
                        log.exception("sample handler failed")
        finally:
            try:
                dev.close()
            except OSError:
                pass
