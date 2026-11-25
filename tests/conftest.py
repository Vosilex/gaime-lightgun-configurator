import pytest


@pytest.fixture(autouse=True)
def _no_real_hardware(monkeypatch):
    """The fake gun shares its port ID with the real one; never let tests open real USB devices."""
    import gaime.devices
    monkeypatch.setattr(gaime.devices, "kbd_interface_service", lambda port_id: None)
    monkeypatch.setattr(gaime.devices, "port_address", lambda port_id: None)
