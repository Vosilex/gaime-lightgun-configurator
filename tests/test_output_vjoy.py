from gaime.output_vjoy import VJoyOutput

AXIS_X, AXIS_Y = 0x30, 0x31


class FakeVJoyDll:
    def __init__(self, enabled=True, status=1, axes=(AXIS_X, AXIS_Y), buttons=8):
        self.enabled, self.vjd_status, self.axes, self.buttons = enabled, status, set(axes), buttons
        self.calls = []

    def vJoyEnabled(self):
        return self.enabled

    def GetVJDStatus(self, dev):
        return self.vjd_status

    def GetVJDAxisExist(self, dev, usage):
        return usage in self.axes

    def GetVJDButtonNumber(self, dev):
        return self.buttons

    def AcquireVJD(self, dev):
        self.calls.append(("acquire", dev))
        self.vjd_status = 0
        return True

    def RelinquishVJD(self, dev):
        self.calls.append(("relinquish", dev))

    def ResetVJD(self, dev):
        self.calls.append(("reset", dev))
        return True

    def SetAxis(self, value, dev, usage):
        self.calls.append(("axis", usage, value))
        return True

    def SetBtn(self, on, dev, n):
        self.calls.append(("btn", n, bool(on)))
        return True


class FakeSend:
    def __init__(self):
        self.calls = []

    def mouse(self, b, down):
        self.calls.append(("mouse", b, down))

    def key(self, vk, down):
        self.calls.append(("key", vk, down))


def ready(dll=None):
    dll = dll or FakeVJoyDll()
    o = VJoyOutput(1, dll=dll, send=FakeSend())
    o.poll()
    return o, dll


def axes(dll):
    return [c for c in dll.calls if c[0] == "axis"]


def test_acquires_and_centres_on_poll():
    o, dll = ready()
    assert o.status() == "ok"
    assert dll.calls[:4] == [("acquire", 1), ("reset", 1), ("axis", AXIS_X, 16384), ("axis", AXIS_Y, 16384)]


def test_move_maps_monitor_to_full_axis_range():
    o, dll = ready()
    o.set_monitor((1920, 0, 1920, 1080))
    dll.calls.clear()
    o.move(1920, 0)
    o.move(3839, 1079)
    o.move(2879.5, 539.5)
    a = axes(dll)
    assert a[0:2] == [("axis", AXIS_X, 0), ("axis", AXIS_Y, 0)]
    assert a[2:4] == [("axis", AXIS_X, 32767), ("axis", AXIS_Y, 32767)]
    assert abs(a[4][2] - 16384) <= 1 and abs(a[5][2] - 16384) <= 1


def test_move_clamps_outside_monitor():
    o, dll = ready()
    o.set_monitor((0, 0, 1920, 1080))
    dll.calls.clear()
    o.move(-50, 5000)
    assert axes(dll) == [("axis", AXIS_X, 0), ("axis", AXIS_Y, 32767)]


def test_buttons_and_offscreen_fire():
    o, dll = ready()
    dll.calls.clear()
    o.joy_button(3, True)
    o.offscreen_fire(True)
    o.offscreen_fire(False)
    assert dll.calls == [("btn", 3, True), ("btn", 6, True), ("btn", 6, False)]  # 6 = reserved reload button
    assert o.offscreen_needs_move is False  # a joystick cannot aim off the screen: no axis move


def test_mouse_and_keys_go_to_sendinput():
    o, _ = ready()
    o.key(0x1B, True)
    o.mouse("left", False)
    assert o._send.calls == [("key", 0x1B, True), ("mouse", "left", False)]


def test_status_not_installed_and_busy_send_nothing():
    o = VJoyOutput(1, dll=None, send=FakeSend(), loader=lambda: None)
    o.poll()
    o.move(10, 10)
    o.joy_button(1, True)
    assert o.status() == "not_installed"
    busy = FakeVJoyDll(status=2)
    o2, _ = ready(busy)
    o2.set_monitor((0, 0, 100, 100))
    o2.move(10, 10)
    o2.joy_button(1, True)
    assert o2.status() == "busy" and busy.calls == []
    disabled = FakeVJoyDll(enabled=False)
    assert ready(disabled)[0].status() == "not_installed"


def test_missing_device():
    assert ready(FakeVJoyDll(status=3))[0].status() == "missing"


def test_no_axes_when_x_missing_or_too_few_buttons():
    assert ready(FakeVJoyDll(axes=(AXIS_Y,)))[0].status() == "no_axes"
    assert ready(FakeVJoyDll(buttons=4))[0].status() == "no_axes"


def test_busy_device_is_acquired_once_freed():
    dll = FakeVJoyDll(status=2)
    o, _ = ready(dll)
    assert o.status() == "busy"
    dll.vjd_status = 1
    o.poll()
    assert o.status() == "ok" and ("acquire", 1) in dll.calls


def test_close_releases_and_relinquishes():
    o, dll = ready()
    o.joy_button(2, True)
    dll.calls.clear()
    o.close()
    assert ("btn", 2, False) in dll.calls and dll.calls[-1] == ("relinquish", 1)
    assert ("axis", AXIS_X, 16384) in dll.calls


def test_load_vjoy_returns_none_for_dll_without_exports(tmp_path, monkeypatch):
    import gaime.output_vjoy as ov
    fake = tmp_path / "vJoyInterface.dll"
    fake.write_bytes(b"x")

    class NoExports:
        def __getattr__(self, name):
            raise AttributeError(name)

    monkeypatch.setattr(ov.ctypes, "WinDLL", lambda path: NoExports())
    assert ov.load_vjoy(str(fake)) is None


def test_existing_devices():
    from gaime.output_vjoy import existing_devices

    class Dll(FakeVJoyDll):
        def GetVJDStatus(self, dev):
            return 1 if dev in (1, 3) else 3

    assert existing_devices(dll=Dll()) == [1, 3]
    assert existing_devices(dll=FakeVJoyDll(enabled=False)) == []
    assert existing_devices(loader=lambda: None) == []


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class FakeTimer:
    made = []

    def __init__(self, delay, fn):
        self.delay, self.fn, self.cancelled = delay, fn, False
        FakeTimer.made.append(self)

    def start(self):
        pass

    def cancel(self):
        self.cancelled = True


def gesture_vjoy(dll=None):
    clock, send = Clock(), FakeSend()
    o = VJoyOutput(1, dll=dll or FakeVJoyDll(), send=send, clock=clock, timer=FakeTimer)
    o.poll()
    o.set_monitor((0, 0, 1000, 500))
    o.set_gestures(True, 40, 300)
    return o, clock, send


def sweep_up(o, clock):
    for i in range(31):
        o.move(500, 450 - 400 * i / 30)
        clock.t += 0.005


def test_vjoy_swipe_taps_an_arrow_key_and_still_moves_the_axes():
    o, clock, send = gesture_vjoy()
    sweep_up(o, clock)
    assert send.calls == [("key", 0x26, True)]  # up arrow
    FakeTimer.made[-1].fn()
    assert send.calls[-1] == ("key", 0x26, False)
    assert axes(o._dll)  # the aim still went to the axes


def test_vjoy_gestures_off_by_default_and_close_releases_a_held_arrow():
    o, _ = ready()
    assert o.gestures is None
    o, clock, send = gesture_vjoy()
    sweep_up(o, clock)
    o.close()
    assert send.calls == [("key", 0x26, True), ("key", 0x26, False)]


def test_vjoy_gestures_work_without_the_vjoy_device():
    o, clock, send = gesture_vjoy(FakeVJoyDll(enabled=False))
    sweep_up(o, clock)
    assert send.calls[0] == ("key", 0x26, True)


def test_poll_reads_the_button_count():
    dll = FakeVJoyDll(buttons=5)
    o = VJoyOutput(1, dll=dll, send=FakeSend())
    o.poll()
    assert o.buttons == 5 and o.status() == "ok"  # 5 buttons: the gun buttons work, only the reload button is missing
    dll.vjd_status = 3  # VJD_MISSING
    o.poll()
    assert o.buttons is None


def test_vjoy_gestures_can_press_joystick_buttons_7_to_10_instead_of_arrows():
    o, clock, send = gesture_vjoy()
    o.set_gesture_target("buttons")
    o._dll.calls.clear()
    sweep_up(o, clock)
    assert send.calls == [] and ("btn", 7, True) in o._dll.calls  # up = button 7
    FakeTimer.made[-1].fn()
    assert o._dll.calls[-1] == ("btn", 7, False)
    from gaime.output_vjoy import GESTURE_BUTTONS
    assert GESTURE_BUTTONS == {"up": 7, "down": 8, "left": 9, "right": 10}


def test_vjoy_gesture_target_switch_releases_a_held_arrow_and_ignores_unknown_targets():
    o, clock, send = gesture_vjoy()
    sweep_up(o, clock)
    o.set_gesture_target("buttons")
    assert send.calls == [("key", 0x26, True), ("key", 0x26, False)]
    o.set_gesture_target("dpad")
    assert o.gesture_target == "buttons"


def test_vjoy_feed_gestures_taps_without_moving_the_axes():
    o, clock, send = gesture_vjoy()
    o._dll.calls.clear()
    for i in range(31):
        o.feed_gestures(500, 450 - 400 * i / 30)
        clock.t += 0.005
    assert send.calls == [("key", 0x26, True)] and not axes(o._dll)
