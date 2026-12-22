"""Decode Meatmeet's hex frames. No Home Assistant imports, so it tests alone.

Every frame is ASCII "ME", a command byte, a length byte, then the payload.
Anything malformed decodes to None.
"""

from __future__ import annotations

from dataclasses import dataclass

PROBE_COMMAND = 0xA6


@dataclass(frozen=True)
class Probe:
    index: int
    sensors: tuple[float, ...]  # sensors 1..5, °C
    meat: float  # what the Meatmeet app shows: the coolest sensor
    ambient: int  # handle temperature, whole °C
    battery: int
    online: bool
    target: float | None  # the cook's target °C from the app, None when no cook is set
    cooking: bool  # a cook is running on this probe (the base shows OFF when not)
    mac: str  # the probe's address as it appears in its frames, lowercase hex
    in_base: bool  # docked in the base (and charging)


def _bytes(frame: str | None) -> bytes | None:
    try:
        raw = bytes.fromhex(frame or "")
    except ValueError:
        return None
    return raw if len(raw) >= 4 and raw[:2] == b"ME" else None


def _i16(raw: bytes, at: int) -> int:
    return int.from_bytes(raw[at : at + 2], "little", signed=True)


def decode_probe(frame: str | None) -> Probe | None:
    raw = _bytes(frame)
    if raw is None or len(raw) < 30 or raw[2] != PROBE_COMMAND:
        return None
    if not 1 <= raw[4] <= 4:
        return None
    mac = raw[5:11]
    if mac == bytes(6) or mac == b"\xff" * 6:
        return None
    sensors = [_i16(raw, 11)] + [_i16(raw, 16 + 2 * i) for i in range(4)]
    if 0 in sensors[1:]:
        return None
    temps = tuple(s / 100 for s in sensors)
    target = _i16(raw, 24)
    return Probe(
        raw[4], temps, min(temps), _i16(raw, 13), raw[15], raw[26] == 1,
        target / 100 if target else None, raw[28] == 1, mac.hex(), raw[27] != 0,
    )


def decode_hub_battery(frame: str | None) -> int | None:
    raw = _bytes(frame)
    return raw[4] if raw and len(raw) > 4 else None


def decode_firmware(frame: str | None) -> str | None:
    raw = _bytes(frame)
    return ".".join(str(b) for b in raw[4 : 4 + raw[3]]) if raw and len(raw) > 4 else None


def decode_buzzer(frame: str | None) -> bool | None:
    raw = _bytes(frame)
    return raw[4] == 1 if raw and len(raw) == 5 and raw[2:4] == b"\x82\x01" else None


def decode_unit_celsius(frame: str | None) -> bool | None:
    raw = _bytes(frame)
    return raw[4] == 1 if raw and len(raw) == 5 and raw[2:4] == b"\x83\x01" else None


def decode_usb_power(frame: str | None) -> bool | None:
    raw = _bytes(frame)
    return raw[4] != 0 if raw and len(raw) == 5 and raw[2:4] == b"\x87\x01" else None


def normalize_address(value: str | None) -> str | None:
    """"B8:..:EE" upper-case from whatever the cloud sends; it appends a stray character."""
    digits = "".join(c for c in (value or "") if c in "0123456789abcdefABCDEF")
    if len(digits) != 12:
        return None
    return ":".join(digits[i : i + 2] for i in range(0, 12, 2)).upper()


def crc8(data: bytes) -> int:
    """CRC-8, polynomial 0x07, init 0x00, no reflection, no final xor."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def split_notification(data: bytes) -> str | None:
    """One Bluetooth notification as the frame's lowercase hex, or None if it isn't one frame.

    Unsolicited frames carry a trailing CRC-8 over the frame; replies to our queries don't.
    shortcut: assumes one whole frame per notification, add reassembly if a proxy with a small MTU splits them
    """
    if len(data) < 4 or data[:2] != b"ME":
        return None
    size = 4 + data[3]
    extra = len(data) - size
    if extra not in (0, 1) or (extra and data[size] != crc8(data[:size])):
        return None
    return data[:size].hex()


def frame_buzzer(on: bool) -> str:
    return f"4d4502010{int(on)}"


def frame_unit(celsius: bool) -> str:
    return f"4d4503010{int(celsius)}"


def frame_target(mac: str, celsius: float | None) -> str:
    """Set a probe's target; None or 0 clears it."""
    value = round((celsius or 0) * 100)
    return f"4d452908{mac}{value.to_bytes(2, 'little', signed=True).hex()}"


def frame_cook_start(mac: str, now: int) -> str:
    # the app writes the Unix time as its ten decimal digits, typed as hex characters
    return f"4d45300c{mac}01{now:010d}"


def frame_cook_stop(mac: str) -> str:
    return f"4d453007{mac}02"


def decode_history(response: dict) -> list[tuple[int, Probe]]:
    """(unix seconds, probe) for every readable reading in one page, in the order given."""
    out = []
    for node in (response or {}).get("ts_data") or []:
        for param in node.get("params") or []:
            for value in param.get("values") or []:
                probe = decode_probe(value.get("val"))
                if probe is not None:
                    out.append((int(value["ts"]), probe))
    return out


def history_next_id(response: dict) -> str | None:
    return next((n["next_id"] for n in (response or {}).get("ts_data") or [] if n.get("next_id")), None)


# The Meatmeet app's own default doneness table: (option label, °C).
PRESETS: list[tuple[str, int]] = [
    (f"{name} · {c} °C", c)
    for name, c in [
        ("Beef · rare", 52), ("Beef · medium rare", 57), ("Beef · medium", 63),
        ("Beef · medium well", 69), ("Beef · well done", 74),
        ("Lamb · rare", 49), ("Lamb · medium rare", 54), ("Lamb · medium", 60),
        ("Lamb · medium well", 65), ("Lamb · well done", 71),
        ("Pork · medium", 63), ("Pork · medium well", 66), ("Pork · well done", 71),
        ("Poultry · medium well", 74), ("Poultry · well done", 77),
        ("Fish · medium", 52), ("Fish · medium well", 60), ("Fish · well done", 64),
        ("Other", 65),
    ]
]
