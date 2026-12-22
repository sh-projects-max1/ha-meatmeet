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
        target / 100 if target else None, raw[28] == 1,
    )


def decode_hub_battery(frame: str | None) -> int | None:
    raw = _bytes(frame)
    return raw[4] if raw and len(raw) > 4 else None


def decode_firmware(frame: str | None) -> str | None:
    raw = _bytes(frame)
    return ".".join(str(b) for b in raw[4 : 4 + raw[3]]) if raw and len(raw) > 4 else None
