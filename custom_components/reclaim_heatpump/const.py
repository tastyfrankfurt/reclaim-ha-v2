"""Constants for the Reclaim heat pump integration."""

DOMAIN = "reclaim_heatpump"

CONF_DEVICE_ID = "device_id"
CONF_CERTIFICATE = "certificate"
CONF_PRIVATE_KEY = "private_key"
CONF_CERTIFICATE_ID = "certificate_id"

# how often to ask for fresh values
POLL_RUNNING_SECONDS = 30
POLL_IDLE_SECONDS = 300

# gaps between power readings longer than this are not counted towards energy
ENERGY_MAX_GAP_SECONDS = 600
