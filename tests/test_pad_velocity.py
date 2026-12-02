import pytest

from gaime.pad_velocity import CATCH_UP_S, FULL_SPEED_SCREENS, VelocityStick

W, H, TICK = 1000, 500, 0.01


class Game:
    """A game whose crosshair moves at FULL_SPEED_SCREENS / scale screens per second at full deflection,
    with a deadzone the stick output already compensates."""

    def __init__(self, v: VelocityStick, x=500.0, y=250.0):
        self.v, self.x, self.y = v, x, y

    def step(self, dx, dy):
        m = (dx * dx + dy * dy) ** 0.5
        if m <= self.v.deadzone:
            return
        lin = (m - self.v.deadzone) / (1 - self.v.deadzone)
        k = FULL_SPEED_SCREENS / self.v.scale
        self.x += dx / m * lin * k * W * TICK
        self.y -= dy / m * lin * k * H * TICK


def run(v, game, path, t0=0.0, seconds=1.0):
    """Tick every 10 ms; path(t) is the gun's aim point or None (no report)."""
    t = t0
    for _ in range(round(seconds / TICK)):
        p = path(t)
        if p is not None:
            v.add(t, *p)
        game.step(*v.deflection(t))
        t += TICK
    return t


def stick(scale=1.0, deadzone=0.2):
    v = VelocityStick(scale=scale, deadzone=deadzone)
    v.set_screen(W, H)
    return v


def test_still_gun_keeps_the_stick_centred():
    v = stick()
    v.add(0.0, 500, 250)
    assert v.deflection(0.0) == (0.0, 0.0)
    assert v.deflection(1.0) == (0.0, 0.0)


def test_crosshair_follows_a_slow_move_with_sparse_reports():
    v = stick()
    game = Game(v)
    run(v, game, lambda t: (500, 250))
    # slow tilt: 200 px/s, reports only every 70 ms (the gun's rate when barely moving)
    run(v, game, lambda t: (500 + 200 * t, 250) if round(t / TICK) % 7 == 0 else None, seconds=1.0)
    run(v, game, lambda t: None, seconds=0.5)
    assert game.x == pytest.approx(500 + 200 * 0.98, abs=3) and game.y == pytest.approx(250, abs=1)
    assert v.deflection(10.0) == (0.0, 0.0)  # caught up: centred


def test_movement_during_a_report_gap_is_delivered_afterwards():
    v = stick()
    game = Game(v, 100, 100)
    run(v, game, lambda t: (100, 100), seconds=0.2)
    # fast sweep; the gun loses the screen for 0.2 s in the middle and reappears further on
    run(v, game, lambda t: None if 0.2 <= t < 0.4 else (100 + 1500 * (t - 0.2), 100), t0=0.2, seconds=0.6)
    run(v, game, lambda t: None, t0=0.8, seconds=1.0)
    assert game.x == pytest.approx(100 + 1500 * 0.59, abs=3)


def test_a_move_faster_than_the_game_saturates_then_arrives():
    v = stick(scale=2.0)  # game crosses the screen in 1 s at full deflection
    game = Game(v, 0, 0)
    run(v, game, lambda t: (0, 0), seconds=0.1)
    v.add(0.1, 900, 0)  # a jump across most of the screen
    dx, dy = v.deflection(0.1)
    assert dx == pytest.approx(1.0) and dy == pytest.approx(0.0, abs=1e-9)
    game.step(dx, dy)
    run(v, game, lambda t: None, t0=0.11, seconds=1.5)
    assert game.x == pytest.approx(900, abs=3)


def test_y_up_is_positive_and_small_moves_clear_the_deadzone():
    v = stick(deadzone=0.2)
    v.add(0.0, 500, 250)
    v.deflection(0.0)
    v.add(0.01, 500, 249)  # 1 px up
    dx, dy = v.deflection(0.01)
    assert dx == 0.0 and 0.2 < dy < 0.25


def test_sensitivity_scales_the_deflection():
    a, b = stick(scale=1.0, deadzone=0.0), stick(scale=2.0, deadzone=0.0)
    for v in (a, b):
        v.add(0.0, 500, 250)
        v.deflection(0.0)
        v.add(0.01, 510, 250)
    da, db = a.deflection(0.01)[0], b.deflection(0.01)[0]
    assert da == pytest.approx(10 / CATCH_UP_S / (FULL_SPEED_SCREENS * W)) and db == pytest.approx(2 * da)


def test_reset_forgets_the_estimate():
    v = stick()
    v.add(0.0, 0, 0)
    v.add(0.01, 900, 250)
    assert v.deflection(0.01) != (0.0, 0.0)
    v.reset()
    v.add(0.02, 900, 250)
    assert v.deflection(0.02) == (0.0, 0.0)
