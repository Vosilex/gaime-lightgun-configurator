import threading

from gaime.reader import GunReader
from tests.fakes import GUN

REPORT = [0x01, 0x02, 0x3D, 0x13, 0x7C, 0x15]


class FakeDevice:
    def __init__(self, reports):
        self.reports = list(reports)
        self.done = threading.Event()

    def open_path(self, path):
        pass

    def read(self, n, timeout):
        if self.reports:
            return self.reports.pop(0)
        self.done.set()
        return []

    def close(self):
        pass


def test_callback_exception_does_not_kill_reader():
    dev = FakeDevice([REPORT, REPORT])
    got, states = [], []

    def on_sample(s):
        got.append(s)
        if len(got) == 1:
            raise IndexError("boom")

    r = GunReader(GUN, on_sample, states.append, open_device=lambda: dev)
    r.start()
    assert dev.done.wait(2)
    r.stop()
    assert len(got) == 2 and states[0] == "active"
