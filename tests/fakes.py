import subprocess

from gaime.devices import GunInfo
from gaime.geometry import Monitor

PORT = "USB\\VID_2E2C&PID_0631\\5&376ABA2D&0&3"
TOUCH_ID = "HID\\VID_2E2C&PID_0631&MI_01\\7&2B5076F7&0&0000"
GUN = GunInfo(port_id=PORT, touch_path=b"path", touch_instance_id=TOUCH_ID)
PRIM = Monitor("\\\\.\\DISPLAY1", 0, 0, 1920, 1080, True)


class FakeOutput:
    def __init__(self):
        self.calls = []
        self.monitors = []

    def move(self, px, py):
        self.calls.append(("move", round(px), round(py)))

    def mouse(self, button, down):
        self.calls.append(("mouse", button, down))

    def key(self, vk, down):
        self.calls.append(("key", vk, down))

    def joy_button(self, n, down):
        self.calls.append(("joy", n, down))

    def pad_button(self, name, down):
        self.calls.append(("pad", name, down))

    def offscreen_fire(self, down):
        self.calls.append(("fire", down))

    def set_monitor(self, rect):
        self.monitors.append(tuple(rect))


class FakeHidHide:
    def __init__(self):
        self.hidden_ids, self.apps, self.cloaked, self.unhidden = [], [], False, []

    def is_installed(self):
        return True

    def register_app(self, exe):
        self.apps.append(exe)

    def cloak_on(self):
        self.cloaked = True

    def hide(self, iid):
        if iid not in self.hidden_ids:
            self.hidden_ids.append(iid)

    def unhide(self, iid):
        self.unhidden.append(iid)
        if iid in self.hidden_ids:
            self.hidden_ids.remove(iid)


class FakeReader:
    instances = []

    def __init__(self, info, on_sample, on_state):
        self.info, self.on_sample, self.on_state = info, on_sample, on_state
        self.started = self.stopped = False
        FakeReader.instances.append(self)

    def start(self):
        self.started = True
        self.on_state("active")

    def stop(self):
        self.stopped = True


def fake_run(stdout="", returncode=0):
    def run(argv, **kwargs):
        return subprocess.CompletedProcess(argv, returncode, stdout=stdout, stderr="")
    return run
