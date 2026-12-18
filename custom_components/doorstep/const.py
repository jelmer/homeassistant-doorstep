"""Constants for the doorstep integration."""

from datetime import timedelta

DOMAIN = "doorstep"

CONF_EXPOSE_PICKUP_CODE = "expose_pickup_code"

# doorstep reads its records from local disk on every request, so asking
# often is cheap. Its own carrier polling runs on a much longer interval.
UPDATE_INTERVAL = timedelta(minutes=5)
