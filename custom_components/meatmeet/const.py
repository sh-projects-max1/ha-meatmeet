"""Constants for Meatmeet."""

DOMAIN = "meatmeet"
BASE_URL = "https://kr2ehidvfh.execute-api.us-east-1.amazonaws.com/dev/v1"
CONF_EMAIL = "email"
CONF_REFRESH_TOKEN = "refresh_token"
# Readings change in the cloud about every 5 s while a temperature is moving.
SCAN_INTERVAL_SECONDS = 10
CONF_SCAN_INTERVAL = "scan_interval"
CONF_ADDRESS = "address"  # Bluetooth-only entries
CONF_BLE_ADDRESSES = "ble_addresses"  # account entries: the bases' Bluetooth addresses
