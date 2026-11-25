import pytest

from gaime.calibration import (TARGETS_FRAC, CalibrationError, apply_homography,
                               fit_homography, select_sample)


def test_fit_recovers_known_homography():
    H = [[0.19, 0.01, 5], [0.0, 0.11, 3], [1e-6, 0, 1]]
    raw = [(x, y) for y in (1000, 5000, 9000) for x in (1000, 5000, 9000)]
    scr = [apply_homography(H, x, y) for x, y in raw]
    fit = fit_homography(raw, scr)
    for (x, y), (sx, sy) in zip(raw, scr):
        fx, fy = apply_homography(fit, x, y)
        assert abs(fx - sx) < 0.01 and abs(fy - sy) < 0.01


def test_fit_result_is_json_friendly():
    raw = [(x, y) for y in (1000, 5000, 9000) for x in (1000, 5000, 9000)]
    fit = fit_homography(raw, [(x / 5, y / 9) for x, y in raw])
    assert isinstance(fit, list) and all(isinstance(v, float) for row in fit for v in row)


def test_fit_rejects_degenerate():
    with pytest.raises(CalibrationError):
        fit_homography([(5000, 5000)] * 9, [(i * 100, i * 50) for i in range(9)])
    with pytest.raises(CalibrationError):
        fit_homography([(i * 1000, i * 1000) for i in range(9)], [(i * 100, i * 100) for i in range(9)])


def test_select_sample_median_of_window_before_press():
    s = [(0.95 + i * 0.005, 4000 + (i % 3), 6000) for i in range(10)] + [(1.01, 9000, 9000)]
    assert select_sample(s, press_t=1.0) == (4001, 6000)


def test_select_sample_rejects_spread():
    s = [(0.95 + i * 0.005, 4000 + i * 40, 6000) for i in range(10)]
    assert select_sample(s, press_t=1.0) is None


def test_select_sample_rejects_too_few():
    assert select_sample([(0.99, 4000, 6000)] * 3, press_t=1.0) is None


def test_targets_are_3x3_grid():
    assert len(TARGETS_FRAC) == 9 and TARGETS_FRAC[0] == (0.1, 0.1) and TARGETS_FRAC[-1] == (0.9, 0.9)


def test_select_sample_accepts_normal_hand_tremor():
    # field measurement at 2 m: typical pre-trigger spread 60-400 units
    s = [(0.95 + i * 0.005, 4000 + (i % 2) * 250, 6000) for i in range(10)]
    assert select_sample(s, press_t=1.0) is not None


# --- move calibration to another monitor (fixes #2) -------------------------------------
from gaime.calibration import retarget_homography  # noqa: E402


def test_retarget_to_monitor_with_same_size_shifts_by_offset():
    h = [[0.192, 0.0, 0.0], [0.0, 0.108, 0.0], [0.0, 0.0, 1.0]]
    h2 = retarget_homography(h, (0, 0, 1920, 1080), (1920, 0, 1920, 1080))
    x, y = apply_homography(h2, 5000, 5000)
    assert abs(x - (1920 + 960)) < 1e-6 and abs(y - 540) < 1e-6


def test_retarget_to_monitor_with_other_size_keeps_proportions():
    h = [[0.192, 0.0, 0.0], [0.0, 0.108, 0.0], [0.0, 0.0, 1.0]]
    h2 = retarget_homography(h, (0, 0, 1920, 1080), (-2560, 100, 2560, 1440))
    x, y = apply_homography(h2, 10000, 10000)  # bottom-right of old -> bottom-right of new
    assert abs(x - 0) < 1e-6 and abs(y - (100 + 1440)) < 1e-6
