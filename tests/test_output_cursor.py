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
