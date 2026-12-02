"""Aim noise measurement. Read-only: never writes to the gun.

Usage: .venv\\Scripts\\python tools\\jitter_log.py <label> [seconds]   e.g. podparty 15
Rest the gun on something steady (a book, a box), aimed at the middle of a lit screen, and do not touch it.
After a 3 s countdown it records the raw touch reports, writes tools/jitter-<label>.csv and prints a summary:
how much the position drifts, and whether the gun sends single bad reports (spikes) that a median filter removes.
The GAIME Lightgun app may keep running: HID input reports reach every reader.
"""
import csv
import statistics
import sys
import time
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gaime.smoothing import STRENGTH_DEFAULT, AimSmoother  # noqa: E402

SPIKE = 300  # raw units (3% of the screen) away from the local median = a bad report, not hand or gun drift


class MedianFilter:
    """Median of the last `size` samples per axis: shows what such a filter would change."""

    def __init__(self, size: int = 5):
        self._xs: deque[int] = deque(maxlen=size)
        self._ys: deque[int] = deque(maxlen=size)

    def add(self, x: int, y: int) -> tuple[int, int]:
        self._xs.append(x)
        self._ys.append(y)
        return sorted(self._xs)[len(self._xs) // 2], sorted(self._ys)[len(self._ys) // 2]


def _pct(values: list[float], p: float) -> float:
    s = sorted(values)
    return s[min(int(len(s) * p), len(s) - 1)] if s else 0.0


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


def _tremor(pts: list[tuple[float, float]], half: int = 25) -> list[float]:
    """Distance from the average of the surrounding ~0.25 s: fast shake, without the slow drift of the aim."""
    out = []
    for i in range(len(pts)):
        win = pts[max(i - half, 0): i + half + 1]
        out.append(_dist(pts[i], (statistics.fmean(q[0] for q in win), statistics.fmean(q[1] for q in win))))
    return out


def analyze(samples: list[tuple[float, bool, int, int]]) -> dict:
    """samples: (time s, in_range, x, y). Returns rate, spread, step sizes, spikes and their run lengths.
    The camera's sleep report (10000, 10000) is counted apart and left out (the app ignores it too)."""
    sleeps = sum(1 for s in samples if s[2] == 10000 and s[3] == 10000)
    samples = [s for s in samples if not (s[2] == 10000 and s[3] == 10000)]
    if len(samples) < 2:
        return {"n": len(samples), "sleeps": sleeps}
    ts = [s[0] for s in samples]
    pts = [(s[2], s[3]) for s in samples]
    dur = ts[-1] - ts[0]
    per_second: dict[int, int] = {}
    for t in ts:
        per_second[int(t - ts[0])] = per_second.get(int(t - ts[0]), 0) + 1
    full = [v for k, v in per_second.items() if k < int(dur)] or list(per_second.values())
    center = (statistics.median(p[0] for p in pts), statistics.median(p[1] for p in pts))
    spread = [_dist(p, center) for p in pts]
    steps = [_dist(a, b) for a, b in zip(pts, pts[1:])]
    # spike = far from the median of its neighbours (2 before, 2 after): one bad report, not a real move
    spikes = []
    for i, p in enumerate(pts):
        win = pts[max(i - 2, 0): i + 3]
        local = (statistics.median(q[0] for q in win), statistics.median(q[1] for q in win))
        spikes.append(_dist(p, local) > SPIKE)
    runs, run = [], 0
    for s in spikes + [False]:
        if s:
            run += 1
        elif run:
            runs.append(run)
            run = 0
    f = MedianFilter(5)
    filtered = [f.add(*p) for p in pts]
    f_spread = [_dist(p, center) for p in filtered]
    f_steps = [_dist(a, b) for a, b in zip(filtered, filtered[1:])]
    sm = AimSmoother(STRENGTH_DEFAULT)
    smoothed = [sm.add(s[0], s[2], s[3]) for s in samples]
    s_steps = [_dist(a, b) for a, b in zip(smoothed, smoothed[1:])]
    return {
        "n": len(samples), "sleeps": sleeps, "seconds": dur, "hz": (len(samples) - 1) / dur if dur > 0 else 0.0,
        "hz_min": min(full), "hz_max": max(full),
        "in_range": sum(s[1] for s in samples) / len(samples),
        "center": center,
        "std": (statistics.pstdev(p[0] for p in pts), statistics.pstdev(p[1] for p in pts)),
        "spread_p95": _pct(spread, 0.95), "spread_max": max(spread),
        "step_mean": statistics.mean(steps), "step_p95": _pct(steps, 0.95), "step_max": max(steps),
        "spikes": sum(spikes), "spike_runs": runs,
        "f_spread_p95": _pct(f_spread, 0.95), "f_spread_max": max(f_spread),
        "f_step_p95": _pct(f_steps, 0.95), "f_step_max": max(f_steps),
        "tremor_p95": _pct(_tremor(pts), 0.95), "s_tremor_p95": _pct(_tremor(smoothed), 0.95),
        "s_step_p95": _pct(s_steps, 0.95), "s_lag": statistics.mean(_dist(a, b) for a, b in zip(pts, smoothed)),
    }


def summary(r: dict) -> str:
    if r["n"] < 2:
        return f"Za mało odczytów ({r['n']}). Czy pistolet jest skierowany na ekran?"
    px = 1920 / 10000  # raw units -> pixels on a 1920-wide screen, for a feel of the size
    runs = r["spike_runs"]
    single = sum(1 for n in runs if n == 1)
    lines = [
        f"Odczyty: {r['n']} w {r['seconds']:.1f} s, średnio {r['hz']:.0f} Hz (w sekundzie od {r['hz_min']} do {r['hz_max']})",
        f"In range: {r['in_range'] * 100:.0f}% odczytów",
        f"Środek: x={r['center'][0]:.0f}, y={r['center'][1]:.0f} (0-10000)",
        "",
        "                          bez filtra        z filtrem (mediana z 5)",
        f"  odchylenie od środka    95%: {r['spread_p95']:5.0f} ({r['spread_p95'] * px:4.0f} px)"
        f"   95%: {r['f_spread_p95']:5.0f} ({r['f_spread_p95'] * px:4.0f} px)",
        f"                          max: {r['spread_max']:5.0f} ({r['spread_max'] * px:4.0f} px)"
        f"   max: {r['f_spread_max']:5.0f} ({r['f_spread_max'] * px:4.0f} px)",
        f"  skok między odczytami   95%: {r['step_p95']:5.0f} ({r['step_p95'] * px:4.0f} px)"
        f"   95%: {r['f_step_p95']:5.0f} ({r['f_step_p95'] * px:4.0f} px)",
        f"                          max: {r['step_max']:5.0f} ({r['step_max'] * px:4.0f} px)"
        f"   max: {r['f_step_max']:5.0f} ({r['f_step_max'] * px:4.0f} px)",
        "",
        f"Wygładzanie (siła {STRENGTH_DEFAULT}): drżenie 95% {r['tremor_p95'] * px:.1f} px -> "
        f"{r['s_tremor_p95'] * px:.1f} px, skok 95% {r['step_p95'] * px:.1f} px -> {r['s_step_p95'] * px:.1f} px, "
        f"średnie przesunięcie {r['s_lag'] * px:.1f} px",
        "",
        f"Uśpienie kamery (odczyt 10000, 10000, pomijany): {r['sleeps']}",
        f"Błędne odczyty (>{SPIKE} od lokalnej mediany): {r['spikes']} "
        f"({r['spikes'] / r['n'] * 100:.2f}%), serii: {len(runs)}, pojedynczych: {single}, "
        f"najdłuższa seria: {max(runs, default=0)}",
        "(px przeliczone dla ekranu 1920 px szerokości)",
    ]
    return "\n".join(lines)


def record(seconds: float) -> list[tuple[float, bool, int, int]]:
    import hid

    from gaime.constants import PID, TOUCH_INTERFACE, VID
    from gaime.report import parse_touch
    paths = [d["path"] for d in hid.enumerate(VID, PID) if d["interface_number"] == TOUCH_INTERFACE]
    if not paths:
        sys.exit("Nie znaleziono pistoletu (interfejs dotyku). Jeśli jest podłączony, HidHide może go ukrywać "
                 "przed tym Pythonem: uruchom raz program ze źródeł (python -m gaime) i spróbuj ponownie.")
    if len(paths) > 1:
        print(f"Znaleziono {len(paths)} pistolety, mierzę pierwszy.")
    dev = hid.device()
    try:
        dev.open_path(paths[0])
    except OSError as e:
        sys.exit(f"Nie można otworzyć pistoletu (HidHide?): {e}")
    for n in (3, 2, 1):
        print(f"Start za {n}... (nie dotykaj pistoletu)")
        time.sleep(1)
    print(f"Nagrywam {seconds:g} s...")
    out, end = [], time.monotonic() + seconds
    try:
        while time.monotonic() < end:
            r = dev.read(64, 200)
            s = parse_touch(r) if r else None
            if s is not None:
                out.append((time.monotonic(), s.in_range, s.x, s.y))
    finally:
        dev.close()
    return out


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    label = sys.argv[1]
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 15.0
    samples = record(seconds)
    path = Path(__file__).with_name(f"jitter-{label}.csv")
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["t", "in_range", "x", "y"])
        t0 = samples[0][0] if samples else 0.0
        w.writerows((f"{t - t0:.4f}", int(ir), x, y) for t, ir, x, y in samples)
    print()
    print(summary(analyze(samples)))
    print(f"\nZapisano: {path}")


if __name__ == "__main__":
    main()
