from tools.jitter_log import analyze, summary


def _samples(points, hz=200):
    return [(i / hz, True, x, y) for i, (x, y) in enumerate(points)]


def test_steady_gun_has_no_spikes():
    r = analyze(_samples([(5000 + (i % 3), 5000 - (i % 2)) for i in range(400)]))
    assert r["spikes"] == 0 and r["spike_runs"] == [] and r["spread_max"] < 5
    assert 199 <= r["hz"] <= 201 and r["in_range"] == 1.0
    assert "Błędne odczyty" in summary(r)


def test_single_spikes_and_bursts_are_counted_and_filtered():
    pts = [(5000, 5000)] * 200
    pts[50] = (9900, 99)  # single bad report
    pts[120] = pts[121] = (9000, 9000)  # burst of 2
    r = analyze(_samples(pts))
    assert r["spikes"] == 3 and sorted(r["spike_runs"]) == [1, 2]
    assert r["step_max"] > 4000 and r["f_step_max"] == 0  # the median of 5 removes both


def test_too_few_samples():
    assert "Za mało" in summary(analyze([]))


def test_summary_reports_smoothing():
    import random
    rnd = random.Random(3)
    r = analyze(_samples([(5000 + rnd.gauss(0, 40), 5000 + rnd.gauss(0, 40)) for _ in range(400)]))
    assert r["s_tremor_p95"] < r["tremor_p95"] and "Wygładzanie (siła 5)" in summary(r)


def test_sleep_report_is_counted_apart():
    pts = [(5000, 5000)] * 100 + [(10000, 10000)]
    r = analyze(_samples(pts))
    assert r["sleeps"] == 1 and r["spikes"] == 0 and r["n"] == 100 and r["spread_max"] == 0
    assert "Uśpienie kamery" in summary(r)
