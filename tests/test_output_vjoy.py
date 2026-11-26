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
    assert dll.calls == [("btn", 3, True), ("btn", 8, True), ("btn", 8, False)]  # 8 = reserved reload button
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
