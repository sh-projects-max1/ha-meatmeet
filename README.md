# Meatmeet for Home Assistant

Reads and controls a Meatmeet X Pro wireless BBQ thermometer (a base with up to 4 probes), over
Bluetooth, through Meatmeet's cloud, or both.

Unofficial: not made by, endorsed by or affiliated with Meatmeet. The cloud link signs in to the
same service the Meatmeet app uses, with your own account.

## Install

Copy `custom_components/meatmeet` into your Home Assistant `config/custom_components/`,
or add this repository to HACS as a custom repository (type: Integration). Restart Home Assistant.

## Set up

Settings → Devices & services → Add integration → Meatmeet, then choose:

- **Sign in with a Meatmeet account**: enter your account email, then the code Meatmeet emails you.
  If the sign-in ever expires, Home Assistant asks you to repeat those two steps.
- **Connect over Bluetooth**: no account. Home Assistant also offers the base by itself when its
  Bluetooth sees it (it advertises as `ME_BOXS01`).
- **Both**: set up the account. Whenever Home Assistant's Bluetooth can reach the base, the account
  entry connects over Bluetooth too, and **Bluetooth is used first**: while it is connected, readings
  and writes use it (readings every second); otherwise the cloud is used, polled as before (at most
  once a minute while Bluetooth is connected). If you had set the base up over Bluetooth alone, signing
  in with the account replaces that entry and the entities keep their ids.

## Bluetooth

Use Home Assistant's own Bluetooth adapter or an ESPHome Bluetooth proxy with `active: true`.

- The base accepts **one** Bluetooth connection. While Home Assistant holds it, the Meatmeet phone
  app works through the cloud (or not at all, without an account).
- **Keep awake** (switch, on by default): the base switches itself off after about 30 idle minutes
  unless something talks to it, so Home Assistant asks it for its status every 15 s while a probe
  is out of the base. When every probe is docked it stops, and the base may sleep.
- The base may stop Bluetooth while it is USB-powered with both probes docked, until a probe is lifted.
- History (below) still needs the account.

## Entities

The base is one device, "Meatmeet", and each probe is its own device, "Meatmeet Probe N", whose
entities are named without the prefix (for example **Temperature**; the entity id is still
`sensor.meatmeet_probe_1_temperature`):

- **Battery** (base), **Connected** (base, cloud connectivity; account entries only), **Bluetooth**
  (base, whether the Bluetooth link is connected) and **USB power** (base, plugged in or not).
- **Signal strength** (Bluetooth, dBm; disabled by default) and **Keep awake** (switch); both only
  where Home Assistant has a Bluetooth link to the base.
- **Buzzer** (switch) and **Display unit** (select, °C or °F on the base's own screen; Home Assistant keeps its own units).
- For each probe N: **Probe N temperature** (the meat temperature, the lowest of the probe's
  five sensors, as the Meatmeet app shows it), **Probe N tip** and **Probe N sensor 2**–**sensor 5**
  (the five sensors along the shaft, numbered from the tip as in the app), **Probe N ambient temperature**
  (the handle, whole °C), **Probe N battery**, **Probe N charging** (docked in the base),
  **Probe N target** (number), **Probe N cooking** (switch) and **Probe N preset** (select).

A probe is unavailable when it is not reporting, or when the base can't be reached (neither Bluetooth
nor the cloud).

## Controls

- **Probe N target** sets the probe's target temperature (0–120 °C, 0 clears it).
- **Probe N cooking** starts and stops the cook. Turning it on is refused if the base can't be reached,
  the probe is still in the base, or it has no target. Whether the base sounds an alarm and ends the
  cook by itself is not guaranteed, so have a Home Assistant automation alert you as well.
- **Probe N preset** writes the target for a doneness (the Meatmeet app's own default table, for
  example "Beef · medium rare · 57 °C"). It shows "Custom" when the probe's target isn't the
  last preset you picked; picking "Custom" does nothing.
- **Buzzer** and **Display unit** control the base.

Writes go over Bluetooth while it is connected (the new value shows within a second), otherwise
through Meatmeet's cloud (within a few seconds).

## History

`meatmeet.get_history` returns a probe's readings from Meatmeet's cloud (oldest first, at most
5,000 per call; it needs the account):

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

Account entries only. Update interval, 5–60 seconds (default 10). Readings change in the cloud about every 5 seconds
while a temperature is moving.

## Diagnostics

Download diagnostics from the device page. The account email, tokens, node id, serial,
Bluetooth address and probe addresses are redacted.

## Not supported

Alarm temperatures (the app never writes the base's alarm setting), two-stage cooks and
rest/flip timers (app-only, driven by the phone).

## Credits

Bluetooth protocol notes cross-checked against netcsk/meatmeet-x-pro-ha.
