from gaime.devices import path_to_instance_id


def test_path_to_instance_id():
    p = r"\\?\HID#VID_2E2C&PID_0631&MI_01#7&2b5076f7&0&0000#{4d1e55b2-f16f-11cf-88cb-001111000030}"
    assert path_to_instance_id(p) == r"HID\VID_2E2C&PID_0631&MI_01\7&2B5076F7&0&0000"


def test_path_to_instance_id_kbd_suffix():
    p = r"\\?\HID#VID_2E2C&PID_0631&MI_00#7&7793935&0&0000#{4d1e55b2-f16f-11cf-88cb-001111000030}\KBD"
    assert path_to_instance_id(p) == r"HID\VID_2E2C&PID_0631&MI_00\7&7793935&0&0000"
