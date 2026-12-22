"""Decoder tests against real frames (probe MACs replaced).

    python -m pytest tests -q
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from pure import frames  # noqa: E402

F1 = "4d45a63101aabbccddee012c0a1b00642a0a2a0a2a0a2a0a000001010000000000000000006020b71e0000000039cd781c00000000"
F2 = "4d45a63102aabbccddee025a0c2100646d0c6d0cb50cbf0c000001000000000000000000006324d547000000000000000000000000"
F3 = "4d45a63102aabbccddee02c60f230064850f750f960e950e00000100000000000000000000ed3aaf53000000000000000000000000"

COOK = "4d45a63101aabbccddee01680d1d0064580d410d450d3d0d44160100012fa0a5020000000020b98325010000000000000000000000"
IDLE = "4d45a63102aabbccddee02960b1f0064930b7a0b8f0b870b000001010000000000000000008d1faf25010000009cc61b0300000000"


def check(frame, idx, sensors, meat, ambient):
    p = frames.decode_probe(frame)
    assert p.index == idx
    assert list(p.sensors) == sensors
    assert p.meat == meat
    assert (p.ambient, p.battery, p.online) == (ambient, 100, True)


def test_real_frames():
    check(F1, 1, [26.04, 26.02, 26.02, 26.02, 26.02], 26.02, 27)
    check(F2, 2, [31.62, 31.81, 31.81, 32.53, 32.63], 31.62, 33)
    check(F3, 2, [40.38, 39.73, 39.57, 37.34, 37.33], 37.33, 35)


def test_target_and_cooking():
    p = frames.decode_probe(COOK)
    assert (p.index, list(p.sensors), p.meat, p.ambient, p.battery) == (
        1, [34.32, 34.16, 33.93, 33.97, 33.89], 33.89, 29, 100)
    assert (p.target, p.cooking) == (57.0, True)
    p = frames.decode_probe(IDLE)
    assert (p.index, p.meat, p.ambient, p.target, p.cooking) == (2, 29.38, 31, None, False)
    for f in (F1, F2, F3):
        p = frames.decode_probe(f)
        assert (p.target, p.cooking) == (None, False)


def test_invalid_probe_frames():
    assert frames.decode_probe("") is None
    assert frames.decode_probe(None) is None
    assert frames.decode_probe("zz") is None
    assert frames.decode_probe(F1[:40]) is None  # too short
    assert frames.decode_probe(F2.replace("6d0c", "0000", 1)) is None  # sensor 2 == 0
    assert frames.decode_probe(F1.replace("aabbccddee01", "000000000000")) is None
    assert frames.decode_probe(F1.replace("aabbccddee01", "ffffffffffff")) is None
    assert frames.decode_probe(F1.replace("4d45a6", "4d45a7", 1)) is None  # command
    assert frames.decode_probe(F1.replace("a63101", "a63100", 1)) is None  # index 0
    assert frames.decode_probe(F1.replace("a63101", "a63105", 1)) is None  # index 5


def test_negative_temperature_is_signed():
    p = frames.decode_probe(F1.replace("2c0a", "0cfe", 1))  # sensor 1 = -5.00
    assert p.sensors[0] == -5.0
    assert p.meat == -5.0


def test_base_frames():
    assert frames.decode_hub_battery("4d4586015e") == 94
    assert frames.decode_firmware("4d4581040100021b") == "1.0.2.27"
    assert frames.decode_hub_battery("") is None
    assert frames.decode_firmware("") is None


MAC = "aabbccddee01"


def test_in_base_and_mac():
    assert frames.decode_probe(IDLE).in_base is True
    assert frames.decode_probe(COOK).in_base is False
    assert frames.decode_probe(IDLE).mac == "aabbccddee02"
    assert frames.decode_probe(COOK).mac == MAC


def test_encoders():
    assert frames.frame_target(MAC, 31.0) == "4d452908aabbccddee011c0c"
    assert frames.frame_target(MAC, 60.0) == "4d452908aabbccddee017017"
    assert frames.frame_target(MAC, None) == "4d452908aabbccddee010000"
    assert frames.frame_target(MAC, 0) == "4d452908aabbccddee010000"
    assert frames.frame_cook_start(MAC, 1797910475) == "4d45300caabbccddee01011797910475"
    assert frames.frame_cook_stop(MAC) == "4d453007aabbccddee0102"
    assert frames.frame_buzzer(True) == "4d45020101"
    assert frames.frame_unit(False) == "4d45030100"


def test_buzzer_and_unit_decoders():
    assert frames.decode_buzzer("4d45820101") is True
    assert frames.decode_buzzer("4d45820100") is False
    assert frames.decode_buzzer("") is None
    assert frames.decode_buzzer("4d45830101") is None
    assert frames.decode_unit_celsius("4d45830101") is True
    assert frames.decode_unit_celsius("4d45830100") is False
    assert frames.decode_unit_celsius("4d45820101") is None


def test_history():
    response = {"ts_data": [{"node_id": "n", "params": [{"param_name": "p", "values": [
        {"ts": 200, "val": IDLE}, {"ts": 150, "val": "zz"}, {"ts": 100, "val": IDLE}]}],
        "next_id": "abc"}]}
    got = frames.decode_history(response)
    assert [ts for ts, _ in got] == [200, 100]
    assert got[0][1].index == 2
    assert frames.history_next_id(response) == "abc"
    empty = {"ts_data": [{"node_id": "n", "params": None}]}
    assert frames.decode_history(empty) == []
    assert frames.history_next_id(empty) is None


def test_presets():
    labels = [label for label, _ in frames.PRESETS]
    assert len(labels) == 19 == len(set(labels))
    assert all(45 <= c <= 80 for _, c in frames.PRESETS)
    assert ("Beef · medium rare · 57 °C", 57) in frames.PRESETS
    assert labels[-1] == "Other · 65 °C"


BLE_PROBE_1 = "4d45a63101aabbccddee01bf0a1d0064a50aa50aa50aa50a00000101000000000000000000585e89b500000000e75ced7400000000cc"


def test_crc8():
    raw = bytes.fromhex(BLE_PROBE_1)
    assert frames.crc8(raw[:-1]) == raw[-1] == 0xCC
    assert frames.crc8(bytes.fromhex("4d45860158")) == 0x05
    assert frames.crc8(b"") == 0


def test_split_notification():
    raw = bytes.fromhex(BLE_PROBE_1)
    assert frames.split_notification(raw) == BLE_PROBE_1[:-2]
    assert len(BLE_PROBE_1[:-2]) == 106
    assert frames.decode_probe(frames.split_notification(raw)).index == 1
    assert frames.split_notification(raw[:-1] + b"\xcd") is None  # bad CRC
    assert frames.split_notification(bytes.fromhex("4d45860158")) == "4d45860158"  # solicited reply
    assert frames.split_notification(bytes.fromhex("4d4586015805")) == "4d45860158"  # unsolicited
    assert frames.split_notification(bytes.fromhex("4d458601")) is None  # shorter than its length says
    assert frames.split_notification(bytes.fromhex("4d4586015805aa")) is None  # two extra bytes
    assert frames.split_notification(b"ME") is None
    assert frames.split_notification(bytes.fromhex("0d45860158")) is None


def test_decode_usb_power():
    assert frames.decode_usb_power("4d45870100") is False
    assert frames.decode_usb_power("4d45870101") is True
    assert frames.decode_usb_power("4d45870102") is True
    assert frames.decode_usb_power("4d45860102") is None
    assert frames.decode_usb_power("") is None
    assert frames.decode_usb_power(None) is None


def test_normalize_address():
    assert frames.normalize_address("aa:bb:cc:dd:ee:ff\x00") == "AA:BB:CC:DD:EE:FF"
    assert frames.normalize_address("AABBCCDDEEFF") == "AA:BB:CC:DD:EE:FF"
    assert frames.normalize_address("aa:bb:cc:dd:ee") is None
    assert frames.normalize_address("aa:bb:cc:dd:ee:ff:00") is None
    assert frames.normalize_address(None) is None
