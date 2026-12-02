import math
import random

from gaime.smoothing import AimSmoother, beta, min_cutoff


def _feed(sm, pts, hz=200, t0=0.0):
    return [sm.add(t0 + i / hz, x, y) for i, (x, y) in enumerate(pts)]


def test_strength_maps_to_cutoff_strong_is_lower():
    assert min_cutoff(1) > min_cutoff(5) > min_cutoff(10)
    assert math.isclose(min_cutoff(1), 3.0) and math.isclose(min_cutoff(10), 0.3)
    assert math.isclose(beta(1), 0.02) and math.isclose(beta(10), 0.002)


def test_first_sample_passes_unchanged():
    assert AimSmoother(5).add(0.0, 1234, 4321) == (1234, 4321)


def test_tremor_is_reduced_while_holding_still():
    rnd = random.Random(1)
    pts = [(5000 + rnd.gauss(0, 30), 5000 + rnd.gauss(0, 30)) for _ in range(400)]
    out = _feed(AimSmoother(5), pts)[50:]
    raw_sd = math.sqrt(sum((x - 5000) ** 2 for x, _ in pts[50:]) / len(out))
    out_sd = math.sqrt(sum((x - 5000) ** 2 for x, _ in out) / len(out))
    assert out_sd < raw_sd / 2


def test_stronger_smooths_more():
    rnd = random.Random(2)
    pts = [(5000 + rnd.gauss(0, 30), 5000) for _ in range(400)]
    sd = {}
    for s in (1, 10):
        out = _feed(AimSmoother(s), pts)[50:]
        sd[s] = math.sqrt(sum((x - 5000) ** 2 for x, _ in out) / len(out))
    assert sd[10] < sd[1]


def test_fast_move_follows_quickly():
    pts = [(1000, 5000)] * 50 + [(1000 + 200 * i, 5000) for i in range(1, 41)] + [(9000, 5000)] * 20
    out = _feed(AimSmoother(5), pts)
    assert abs(out[-11][0] - 9000) < 400  # 10 reports (50 ms) after a fast sweep it is nearly there


def test_gap_or_reset_starts_fresh():
    sm = AimSmoother(10)
    _feed(sm, [(1000, 1000)] * 20)
    assert sm.add(0.7, 8000, 8000) == (8000, 8000)  # 0.6 s without reports: no glide from the old place
    sm.reset()
    assert sm.add(0.71, 3000, 3000) == (3000, 3000)


def test_short_gaps_keep_smoothing():
    sm = AimSmoother(5)
    _feed(sm, [(5000, 5000)] * 20)
    x, _ = sm.add(0.1 + 0.25, 5300, 5000)  # 0.25 s gap while the gun sees the screen poorly
    assert 5000 < x < 5300
