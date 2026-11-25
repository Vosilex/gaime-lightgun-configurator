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


# --- residual correction (decision gate after field measurement) -------------------
from gaime.calibration import calibrated_point, fit_correction  # noqa: E402

RECT = (0, 0, 1920, 1080)
GRID_PX = [(fx * 1920, fy * 1080) for fy in (0.1, 0.5, 0.9) for fx in (0.1, 0.5, 0.9)]
SCALE = [[0.192, 0.0, 0.0], [0.0, 0.108, 0.0], [0.0, 0.0, 1.0]]


def test_correction_is_zero_for_perfect_fit():
    raw = [(x / 0.192, y / 0.108) for x, y in GRID_PX]
    corr = fit_correction(SCALE, raw, GRID_PX)
    assert all(abs(dx) < 1e-6 and abs(dy) < 1e-6 for dx, dy in corr)


def test_correction_makes_grid_points_exact_and_interpolates_between():
    raw = [(x / 0.192, y / 0.108) for x, y in GRID_PX]
    raw[4] = (raw[4][0] + 100, raw[4][1])  # centre reads 19.2 px too far right
    corr = fit_correction(SCALE, raw, GRID_PX)
    x, y = calibrated_point(SCALE, corr, RECT, *raw[4])
    # correction is looked up at the homography's prediction (979 px), so it is near-exact, not exact
    assert abs(x - 960) < 1.0 and abs(y - 540) < 1e-6
    # halfway between left-middle (0.1) and centre (0.5) gets half of the centre's correction
    mx, _ = calibrated_point(SCALE, corr, RECT, 576 / 0.192, 540 / 0.108)
    assert abs(mx - (576 - 9.6)) < 1e-6


def test_calibrated_point_without_correction_is_homography():
    assert calibrated_point(SCALE, None, RECT, 5000, 5000) == apply_homography(SCALE, 5000, 5000)


def test_select_sample_accepts_normal_hand_tremor():
    s = [(0.95 + i * 0.005, 4000 + (i % 2) * 250, 6000) for i in range(10)]
    assert select_sample(s, press_t=1.0) is not None
