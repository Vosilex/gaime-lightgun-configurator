from gaime.output_cursor import MOUSEEVENTF_ABSOLUTE, MOUSEEVENTF_MOVE, CursorOutput


def make():
    out = CursorOutput(vdesk=lambda: (0, 0, 1920, 1080))
    sent = []
    out._emit = lambda inp: sent.append((inp.u.mi.dx, inp.u.mi.dy, inp.u.mi.dwFlags))
    return out, sent


def test_absolute_move_by_default():
    out, sent = make()
    out.move(100, 100)
    assert len(sent) == 1 and sent[0][2] & MOUSEEVENTF_ABSOLUTE


def test_relative_first_move_sets_reference_only():
    out, sent = make()
    out.set_relative(True)
    out.move(100, 100)
    assert sent == []
    out.move(110, 95)
    assert sent == [(10, -5, MOUSEEVENTF_MOVE)]


def test_relative_scale_and_subpixel_rest():
    out, sent = make()
    out.set_relative(True, 0.5)
    for x in (0, 1, 2, 3, 4):
        out.move(x, 0)
    assert sum(dx for dx, _dy, _f in sent) == 2  # 4 x 0.5 px: rounded with the remainder carried, never lost


def test_set_relative_resets_reference():
    out, sent = make()
    out.set_relative(True)
    out.move(0, 0)
    out.move(50, 0)
    out.set_relative(True, 2.0)
    out.move(500, 0)
    assert len(sent) == 1 and out.scale == 2.0


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class FakeTimer:
    made = []

    def __init__(self, delay, fn):
        self.delay, self.fn, self.cancelled, self.started = delay, fn, False, False
        FakeTimer.made.append(self)

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True


def gesture_cursor():
    clock = Clock()
    out = CursorOutput(vdesk=lambda: (0, 0, 1920, 1080), clock=clock, timer=FakeTimer)
    out._emit = lambda inp: None
    keys = []
    out.key = lambda vk, down: keys.append((vk, down))
    out.set_monitor((0, 0, 1000, 500))
    out.set_gestures(True, 40)
    return out, clock, keys


def sweep(out, clock, x0, x1, y=250):
    for i in range(31):
        out.move(x0 + (x1 - x0) * i / 30, y)
        clock.t += 0.005


def test_a_swipe_taps_the_arrow_its_way_and_the_timer_releases_it():
    from gaime.pad_gesture import FLICK_S
    out, clock, keys = gesture_cursor()
    sweep(out, clock, 900, 100)
    assert keys == [(0x25, True)]  # left arrow down
    timer = FakeTimer.made[-1]
    assert timer.started and timer.delay == FLICK_S
    timer.fn()
    assert keys == [(0x25, True), (0x25, False)]


def test_slow_aiming_taps_nothing_and_gestures_are_off_by_default():
    out, clock, keys = gesture_cursor()
    for i in range(201):
        out.move(100 + 4 * i, 250)
        clock.t += 0.01  # 400 px/s: never 40 % within 0.3 s
    assert keys == []
    plain = CursorOutput(vdesk=lambda: (0, 0, 1920, 1080))
    assert plain.gestures is None


def test_turning_gestures_off_or_closing_releases_a_held_arrow():
    out, clock, keys = gesture_cursor()
    sweep(out, clock, 100, 900)
    out.set_gestures(False, 40)
    assert keys == [(0x27, True), (0x27, False)] and FakeTimer.made[-1].cancelled
    out.set_gestures(True, 40)
    clock.t += 1
    sweep(out, clock, 900, 100)
    out.close()
    assert keys[-1] == (0x25, False)


def test_arrow_keys_are_sent_as_extended_keys():
    from gaime.output_cursor import KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP
    out = CursorOutput(vdesk=lambda: (0, 0, 1920, 1080))
    sent = []
    out._emit = lambda inp: sent.append((inp.u.ki.wVk, inp.u.ki.dwFlags))
    out.key(0x26, True)
    out.key(0x26, False)
    out.key(0x41, True)
    assert sent[0] == (0x26, KEYEVENTF_EXTENDEDKEY)
    assert sent[1] == (0x26, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP)
    assert sent[2] == (0x41, 0)


def test_cursor_gestures_take_the_sweep_time():
    out, clock, keys = gesture_cursor()
    out.set_gestures(True, 40, 600)
    assert out.gestures.window == 0.6
    for i in range(61):
        out.move(100 + 800 * i / 60, 250)  # 80 % in 0.6 s: 40 % in 0.3 s, fine for 600 ms
        clock.t += 0.01
    assert keys and keys[0] == (0x27, True)
