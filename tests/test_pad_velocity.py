import math

import pytest

from gaime.pad_velocity import FULL_SPEED_SCREENS, WINDOW_S, VelocityStick


def _move(v, t0, t1, x0, x1, y=500.0, hz=200):
    n = int((t1 - t0) * hz)
    for i in range(n + 1):
        f = i / n
        v.add(t0 + f * (t1 - t0), x0 + f * (x1 - x0), y)


def test_still_gun_keeps_the_stick_centred():
    v = VelocityStick()
    v.set_screen(1000, 500)
    v.add(0.0, 500, 250)
    assert v.deflection(0.0) == (0.0, 0.0)
    assert v.deflection(1.0) == (0.0, 0.0)


def test_speed_maps_to_deflection_with_scale():
    v = VelocityStick(scale=1.0, deadzone=0.0)
    v.set_screen(1000, 500)
    # half the full speed: full = FULL_SPEED_SCREENS screen widths per second
    speed = 0.5 * FULL_SPEED_SCREENS * 1000
    _move(v, 0.0, 0.2, 0, speed * 0.2)
    dx, dy = v.deflection(0.2)
    assert dx == pytest.approx(0.5, abs=0.03) and dy == pytest.approx(0.0, abs=1e-6)
    v2 = VelocityStick(scale=2.0, deadzone=0.0)
    v2.set_screen(1000, 500)
    _move(v2, 0.0, 0.2, 0, speed * 0.2)
    assert v2.deflection(0.2)[0] == pytest.approx(1.0, abs=0.03)


def test_deflection_is_clamped_and_y_up_is_positive():
    v = VelocityStick(scale=5.0, deadzone=0.0)
    v.set_screen(1000, 500)
    for i in range(41):
        v.add(i / 200, 500, 500 - i * 10)  # moving up the screen, very fast
    dx, dy = v.deflection(0.2)
    assert dx == pytest.approx(0.0, abs=1e-6) and dy == pytest.approx(1.0)


def test_anti_deadzone_lifts_small_moves():
    v = VelocityStick(scale=1.0, deadzone=0.2)
    v.set_screen(1000, 500)
    speed = 0.1 * FULL_SPEED_SCREENS * 1000  # 10% deflection
    _move(v, 0.0, 0.2, 0, speed * 0.2)
    assert v.deflection(0.2)[0] == pytest.approx(0.2 + 0.8 * 0.1, abs=0.03)


def test_stick_returns_to_centre_when_reports_stop():
    v = VelocityStick(deadzone=0.2)
    v.set_screen(1000, 500)
    _move(v, 0.0, 0.2, 0, 300)
    assert v.deflection(0.2)[0] > 0.2
    assert v.deflection(0.2 + WINDOW_S + 0.01) == (0.0, 0.0)  # the gun stopped: no more reports


def test_reset_forgets_the_history():
    v = VelocityStick()
    v.set_screen(1000, 500)
    _move(v, 0.0, 0.2, 0, 300)
    v.reset()
    v.add(0.21, 900, 250)
    assert v.deflection(0.21) == (0.0, 0.0)
    assert math.isclose(WINDOW_S, 0.05)
