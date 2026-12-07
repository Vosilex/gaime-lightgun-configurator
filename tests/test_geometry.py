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


# Windows may renumber \.\DISPLAYn after a restart; two screens with the same resolution then swap names.
U1, U2 = r"\?\display#gsm5a92#5&1&0&uid4357#{x}", r"\?\display#gsm5a92#5&1&0&uid4358#{x}"


def test_same_screen_by_uid_when_known_else_by_display_name():
    from gaime.geometry import same_screen
    a = Monitor(r"\.\DISPLAY1", 0, 0, 1920, 1080, True, U1)
    assert same_screen(a, Monitor(r"\.\DISPLAY2", 0, 0, 1920, 1080, True, U1))
    assert not same_screen(a, Monitor(r"\.\DISPLAY1", 0, 0, 1920, 1080, True, U2))
    assert same_screen(a, Monitor(r"\.\DISPLAY1", 0, 0, 1920, 1080, True))  # old config: no uid


def test_resolve_monitor_follows_the_screen_when_windows_renumbers_the_displays():
    saved = Monitor(r"\.\DISPLAY2", 1920, 0, 1920, 1080, False, U2)
    now = [Monitor(r"\.\DISPLAY1", 1920, 0, 1920, 1080, False, U2),
           Monitor(r"\.\DISPLAY2", 0, 0, 1920, 1080, True, U1)]
    assert resolve_monitor(saved, now) == (now[0], False)


def test_screen_uid_takes_the_active_screen_of_the_display():
    import ctypes
    from gaime.geometry import screen_uid

    class FakeUser32:
        def EnumDisplayDevicesW(self, device, i, ref, flags):
            entries = [(0, ""), (1, U2.upper())]  # an inactive entry first
            if i >= len(entries):
                return 0
            dd = ctypes.cast(ref, ctypes.POINTER(type(ref._obj))).contents
            dd.StateFlags, dd.DeviceID = entries[i]
            return 1
    assert screen_uid(r"\.\DISPLAY1", FakeUser32()) == U2.lower()
