# Changelog

## 0.3.0

New per probe: **Probe N cooking** (on while the Meatmeet app is running a cook on that probe, as the
base shows it) and **Probe N target** (the cook's target temperature from the app, unknown when no cook is set).

## 0.2.0

The five sensors along each probe's shaft are now their own temperature sensors (Probe N tip,
Probe N sensor 2–5, numbered from the tip as in the Meatmeet app), so they get history and
statistics. They replace the `sensor_1`–`sensor_5` attributes on Probe N temperature.

## 0.1.0

First release: probe temperatures, ambient temperatures and batteries, the base's
battery and cloud connectivity, read from Meatmeet's cloud every 10 s.
