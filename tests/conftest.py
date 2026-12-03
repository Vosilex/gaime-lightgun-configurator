import pytest


@pytest.fixture(autouse=True)
def _no_real_hardware(monkeypatch):
    """The fake gun shares its port ID with the real one; never let tests open real USB devices."""
    import gaime.devices
    monkeypatch.setattr(gaime.devices, "kbd_interface_service", lambda port_id: None)
    monkeypatch.setattr(gaime.devices, "port_address", lambda port_id: None)
    import gaime.output_vjoy
    monkeypatch.setattr(gaime.output_vjoy, "load_vjoy", lambda *a, **k: None)  # never the real vJoy
    import gaime.output_vigem
    monkeypatch.setattr(gaime.output_vigem, "load_vgamepad", lambda: None)  # never a real ViGEm pad
    monkeypatch.setattr(gaime.output_vigem, "bus_state", lambda: "ok")  # the bus check is tested on its own
