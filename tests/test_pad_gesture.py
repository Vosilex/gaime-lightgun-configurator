from gaime.pad_gesture import WINDOW_S, SwipeDetector


def detector(pct=40):
    d = SwipeDetector(pct)
    d.set_screen(1000, 500)
    return d


def sweep(d, t0, p0, p1, seconds, hz=200, gap=None):
    """Feed a straight sweep; gap=(start, end) as fractions of the sweep with no reports. Returns the detections."""
    n = max(int(seconds * hz), 1)
    found = []
    for i in range(n + 1):
        f = i / n
        if gap and gap[0] <= f < gap[1]:
            continue
        r = d.add(t0 + f * seconds, p0[0] + f * (p1[0] - p0[0]), p0[1] + f * (p1[1] - p0[1]))
        if r:
            found.append(r)
    return found


def test_fast_sweeps_in_four_directions():
    assert sweep(detector(), 0, (100, 250), (900, 250), 0.15) == ["right"]
    assert sweep(detector(), 0, (900, 250), (100, 250), 0.15) == ["left"]
    assert sweep(detector(), 0, (500, 450), (500, 50), 0.15) == ["up"]
    assert sweep(detector(), 0, (500, 50), (500, 450), 0.15) == ["down"]


def test_slow_aiming_and_short_moves_are_not_swipes():
    assert sweep(detector(), 0, (100, 250), (900, 250), 2.0) == []  # slow: never 40 % within the window
    assert sweep(detector(), 0, (400, 250), (600, 250), 0.1) == []  # fast but only 20 %


def test_diagonal_sweep_is_ignored():
    assert sweep(detector(), 0, (100, 50), (700, 450), 0.15) == []  # 60 % x, 80 % y: no clear direction


def test_a_sweep_across_a_report_gap_still_counts():
    assert sweep(detector(), 0, (100, 250), (900, 250), 0.2, gap=(0.2, 0.8)) == ["right"]


def test_one_sweep_triggers_once_and_the_threshold_applies():
    assert sweep(detector(), 0, (0, 250), (1000, 250), 0.25) == ["right"]  # not again for the rest of the sweep
    assert sweep(detector(pct=20), 0, (400, 250), (600, 250), 0.1) == ["right"]
    assert WINDOW_S == 0.3


def test_a_longer_sweep_time_accepts_slower_sweeps():
    assert sweep(SwipeDetectorAt(40, 200), 0, (100, 250), (900, 250), 0.6) == []  # 40 % needs 0.3 s > 0.2 s
    assert sweep(SwipeDetectorAt(40, 600), 0, (100, 250), (900, 250), 0.6) == ["right"]


def SwipeDetectorAt(pct, window_ms):  # noqa: N802
    d = SwipeDetector(pct, window_ms)
    d.set_screen(1000, 500)
    return d
