from gaime.devices import path_to_instance_id


def test_path_to_instance_id():
    p = r"\\?\HID#VID_2E2C&PID_0631&MI_01#7&2b5076f7&0&0000#{4d1e55b2-f16f-11cf-88cb-001111000030}"
    assert path_to_instance_id(p) == r"HID\VID_2E2C&PID_0631&MI_01\7&2B5076F7&0&0000"


def test_path_to_instance_id_kbd_suffix():
    p = r"\\?\HID#VID_2E2C&PID_0631&MI_00#7&7793935&0&0000#{4d1e55b2-f16f-11cf-88cb-001111000030}\KBD"
    assert path_to_instance_id(p) == r"HID\VID_2E2C&PID_0631&MI_00\7&7793935&0&0000"


def test_serial_ignore_command_targets_the_gun_model():
    from gaime.devices import serial_ignore_command
    exe, args = serial_ignore_command()
    assert exe.lower().endswith("reg.exe")
    assert r"HKLM\SYSTEM\CurrentControlSet\Control\UsbFlags" in args and "IgnoreHWSerNum2E2C0631" in args
    assert "REG_BINARY" in args and "/d 01" in args and "/f" in args


def test_serial_ignored_reads_the_registry(monkeypatch):
    import gaime.devices as d

    class Key:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(d.winreg, "OpenKey", lambda *a: Key())
    monkeypatch.setattr(d.winreg, "QueryValueEx", lambda k, n: (b"\x01", 3))
    assert d.serial_ignored() is True
    monkeypatch.setattr(d.winreg, "QueryValueEx", lambda k, n: (_ for _ in ()).throw(FileNotFoundError()))
    assert d.serial_ignored() is False
