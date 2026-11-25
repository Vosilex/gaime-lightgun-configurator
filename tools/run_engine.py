"""Hardware smoke test for the engine (plan Task 5 step 6). No UI.

Usage: .venv\\Scripts\\python tools\\run_engine.py [seconds]
Aim the gun: the cursor follows (uncalibrated = raw mapped linearly to the primary monitor),
trigger clicks. Logs state changes, gun keys and processing latency.
"""
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ctypes  # noqa: E402

ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))

from gaime.config import Config  # noqa: E402
from gaime.engine import Engine  # noqa: E402
from gaime.hidhide import HidHide  # noqa: E402
from gaime.keys import GunKeyListener  # noqa: E402
from gaime.output_cursor import CursorOutput  # noqa: E402


class TimedOutput(CursorOutput):
    def __init__(self):
        super().__init__()
        self.lat = []
        self.t_in = None

    def move(self, px, py):
        super().move(px, py)
        if self.t_in is not None:
            self.lat.append((time.perf_counter() - self.t_in) * 1000)


def main():
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 30
    out = TimedOutput()
    eng = Engine(Config(profiles={}), HidHide(), out, app_paths=[sys.executable])
    orig = eng._on_sample

    def timed(port, s):
        out.t_in = time.perf_counter()
        orig(port, s)
    eng._on_sample = timed
    keys = GunKeyListener(lambda port, b, down: (print(f"KEY {b} {'down' if down else 'up'}"), eng.on_key(port, b, down)))
    keys.start()
    eng.start()
    last = None
    t_end = time.time() + secs
    while time.time() < t_end:
        st = eng.status()
        if st != last:
            print("STATE", st, "hidhide_error:", eng.hidhide_error)
            last = st
        time.sleep(1)
        eng.poll_devices()
    eng.stop()
    keys.stop()
    if out.lat:
        lat = sorted(out.lat)
        print(f"samples={len(lat)} median={statistics.median(lat):.3f} ms "
              f"p99={lat[int(len(lat) * 0.99) - 1]:.3f} ms max={lat[-1]:.3f} ms")
    else:
        print("no samples (gun not aimed at the screen?)")


if __name__ == "__main__":
    main()
