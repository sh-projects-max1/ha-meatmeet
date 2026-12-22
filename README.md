# Meatmeet for Home Assistant

Reads and controls a Meatmeet X Pro wireless BBQ thermometer (a WiFi base with up to 4 probes).
The device has no local API, so everything comes from Meatmeet's cloud.

Unofficial: not made by, endorsed by or affiliated with Meatmeet. It signs in to the same cloud
service the Meatmeet app uses, with your own account.

## Install

Copy `custom_components/meatmeet` into your Home Assistant `config/custom_components/`,
or add this repository to HACS as a custom repository (type: Integration). Restart Home Assistant.

## Set up

Settings → Devices & services → Add integration → Meatmeet. Enter your Meatmeet account email,
then the code Meatmeet emails you. If the sign-in ever expires, Home Assistant asks you to
repeat those two steps.

## Entities

One device, "Meatmeet":

- **Battery** (base) and **Connected** (base, cloud connectivity).
- **Buzzer** (switch) and **Display unit** (select, °C or °F on the base's own screen; Home Assistant keeps its own units).
- For each probe N: **Probe N temperature** (the meat temperature, the lowest of the probe's
  five sensors, as the Meatmeet app shows it), **Probe N tip** and **Probe N sensor 2**–**sensor 5**
  (the five sensors along the shaft, numbered from the tip as in the app), **Probe N ambient temperature**
  (the handle, whole °C), **Probe N battery**, **Probe N charging** (docked in the base),
  **Probe N target** (number), **Probe N cooking** (switch) and **Probe N preset** (select).

A probe is unavailable when it is not reporting, or when the base is offline.

## Controls

- **Probe N target** sets the probe's target temperature (0–120 °C, 0 clears it).
- **Probe N cooking** starts and stops the cook. Turning it on is refused if the base is offline,
  the probe is still in the base, or it has no target. Whether the base sounds an alarm and ends the
  cook by itself is not guaranteed, so have a Home Assistant automation alert you as well.
- **Probe N preset** writes the target for a doneness (the Meatmeet app's own default table, for
  example "Beef · medium rare · 57 °C"). It shows "Custom" when the probe's target isn't the
  last preset you picked; picking "Custom" does nothing.
- **Buzzer** and **Display unit** control the base.

Writes go through Meatmeet's cloud; the new value shows within a few seconds.

## History

`meatmeet.get_history` returns a probe's readings from Meatmeet's cloud (oldest first, at most
5,000 per call):

```yaml
action: meatmeet.get_history
data:
  probe: 1
  start: "2026-12-22 12:00:00"   # default: 3 hours ago
  end: "2026-12-22 15:00:00"     # default: now
response_variable: cook
# cook.readings: [{time, meat, tip, sensors, ambient, battery, target, cooking, in_base}, ...]
```

If more than one Meatmeet account is set up, add `config_entry_id`.

## Options

Update interval, 5–60 seconds (default 10). Readings change in the cloud about every 5 seconds
while a temperature is moving.

## Diagnostics

Download diagnostics from the device page. The account email, tokens, node id, serial,
Bluetooth address and probe addresses are redacted.

## Not supported

Alarm temperatures (the app never writes the base's alarm setting), two-stage cooks and
rest/flip timers (app-only, driven by the phone), and Bluetooth (planned separately).
