from gaime.geometry import Monitor, resolve_monitor, to_absolute

PRIM = Monitor(r"\\.\DISPLAY1", 0, 0, 1920, 1080, True)
SEC = Monitor(r"\\.\DISPLAY2", 1920, 0, 1920, 1080, False)


def test_to_absolute_two_monitors():
    vd = (0, 0, 3840, 1080)
    assert to_absolute(0, 0, vd) == (0, 0)
    assert to_absolute(3839, 1079, vd) == (65535, 65535)
    ax, ay = to_absolute(1919.5, 539.5, vd)
    assert abs(ax - 32767) <= 1 and abs(ay - 32767) <= 1


def test_to_absolute_clamps_and_handles_negative_origin():
    vd = (-1920, 0, 3840, 1080)
    assert to_absolute(-1920, 0, vd) == (0, 0)
    assert to_absolute(5000, -50, vd) == (65535, 0)


def test_resolve_monitor_fallback_and_stale_flag():
    assert resolve_monitor(PRIM, [PRIM, SEC]) == (PRIM, False)
    assert resolve_monitor(SEC, [PRIM]) == (PRIM, True)
    changed = Monitor(r"\\.\DISPLAY1", 0, 0, 2560, 1440, True)
    assert resolve_monitor(changed, [PRIM]) == (PRIM, True)
    assert resolve_monitor(None, [SEC, PRIM]) == (PRIM, False)


def test_resolve_monitor_with_no_monitors():
    mon, stale = resolve_monitor(PRIM, [])
    assert mon == PRIM and stale is False
    mon, stale = resolve_monitor(None, [])
    assert (mon.w, mon.h) == (1920, 1080)


def test_pick_screen_by_geometry():
    from gaime.geometry import pick_screen
    screens = [(0, 0, 1920, 1080, 1.0), (1920, 0, 1920, 1080, 1.0)]
    assert pick_screen(screens, SEC) == 1
    assert pick_screen(screens, PRIM) == 0
    hidpi = [(0, 0, 1280, 720, 1.5), (1280, 0, 1920, 1080, 1.0)]
    assert pick_screen(hidpi, Monitor("x", 0, 0, 1920, 1080, True)) == 0
    assert pick_screen(screens, Monitor("y", 5000, 0, 800, 600, False)) is None
