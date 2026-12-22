# Meatmeet for Home Assistant

Reads a Meatmeet X Pro wireless BBQ thermometer (a WiFi base with up to 4 probes).
The device has no local API, so everything comes from Meatmeet's cloud.

Unofficial: not made by, endorsed by or affiliated with Meatmeet. It signs in to the same cloud
service the Meatmeet app uses, with your own account, and only reads from it.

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
- For each probe N: **Probe N temperature** (the meat temperature, the lowest of the probe's
  five sensors, as the Meatmeet app shows it), **Probe N tip** and **Probe N sensor 2**–**sensor 5**
  (the five sensors along the shaft, numbered from the tip as in the app), **Probe N ambient temperature**
  (the handle, whole °C) **Probe N battery**, **Probe N target** (the cook's target from the app) and
  **Probe N cooking** (on while a cook is running).

A probe is unavailable when it is not reporting, or when the base is offline.

## Polling

The integration polls Meatmeet's cloud every 10 seconds (fixed). Readings change in the cloud
about every 5 seconds while a temperature is moving.

## Not supported

Writing to the device (target/alarm temperatures, buzzer), cook programs, history, BLE,
charging/in-base status, the Celsius/Fahrenheit display setting, an options flow, diagnostics.
