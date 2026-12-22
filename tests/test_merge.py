"""merge(): the Bluetooth link's readings over the cloud's.

    python -m pytest tests -q
"""

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parent))
from pure import merge_module  # noqa: E402

merge = merge_module.merge
CLOUD = {
    "battery": 90,
    "firmware": "1.0.0.1",
    "buzzer": True,
    "celsius": True,
    "usb_power": None,
    "hub": {"x": "y"},
    "connected": True,
    "probes": {"Probe_1": "cloud1", "Probe_2": "cloud2"},
}


def link(connected, **kw):
    values = dict(
        battery=None, firmware=None, buzzer=None, celsius=None, usb_power=None, probes={}
    )
    return SimpleNamespace(connected=connected, **{**values, **kw})


def test_no_link():
    node = merge(CLOUD, None)
    assert node["bluetooth"] is None and node["reachable"] is True
    assert node["battery"] == 90 and node["probes"] == CLOUD["probes"]
    assert node["probes"] is not CLOUD["probes"]  # the cloud's copy is never mutated


def test_disconnected_link_keeps_cloud_values():
    node = merge(CLOUD, link(False, battery=50, probes={"Probe_1": "ble1"}))
    assert node["bluetooth"] is False
    assert node["battery"] == 90 and node["probes"]["Probe_1"] == "cloud1"
    assert node["reachable"] is True


def test_connected_link_wins_and_keeps_cloud_only_probes():
    node = merge(CLOUD, link(True, battery=50, usb_power=False, probes={"Probe_1": "ble1"}))
    assert node["bluetooth"] is True
    assert node["battery"] == 50 and node["usb_power"] is False
    assert node["firmware"] == "1.0.0.1"  # BLE hasn't said yet
    assert node["probes"] == {"Probe_1": "ble1", "Probe_2": "cloud2"}


def test_reachable():
    assert merge(None, link(True))["reachable"] is True
    assert merge(None, link(False))["reachable"] is False
    assert merge(None, None)["reachable"] is False
    assert merge({**CLOUD, "connected": False}, link(False))["reachable"] is False
    assert merge({**CLOUD, "connected": False}, link(True))["reachable"] is True
    assert merge({**CLOUD, "connected": None}, None)["reachable"] is True


def test_ble_only_defaults():
    node = merge(None, link(True, probes={"Probe_1": "ble1"}))
    assert node["hub"] == {} and node["connected"] is None and node["battery"] is None
