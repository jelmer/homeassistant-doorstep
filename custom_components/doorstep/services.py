"""Actions for the doorstep integration."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

import voluptuous as vol
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service

from .api import (
    DoorstepError,
    DoorstepNotFoundError,
    DoorstepParcelExistsError,
    is_valid_tracking_number,
)
from .const import CONF_EXPOSE_PICKUP_CODE, DOMAIN
from .coordinator import DoorstepConfigEntry, DoorstepCoordinator

ATTR_TRACKING_NUMBER = "tracking_number"
ATTR_CARRIER = "carrier"
ATTR_DESCRIPTION = "description"
ATTR_POSTCODE = "postcode"

SERVICE_ADD_PARCEL = "add_parcel"
SERVICE_REFRESH_PARCEL = "refresh_parcel"
SERVICE_REMOVE_PARCEL = "remove_parcel"

# Where doorstep keeps a locker code in the history of a parcel's record.
RECORD_PICKUP_CODE = "accessCode"


def _tracking_number(value: Any) -> str:
    tracking_number: str = cv.string(value).strip()
    if not is_valid_tracking_number(tracking_number):
        raise vol.Invalid(
            "a tracking number may only contain letters, digits, '-' and '_'"
        )
    return tracking_number


_PARCEL_FIELDS = {
    vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
    vol.Required(ATTR_TRACKING_NUMBER): _tracking_number,
}
PARCEL_SCHEMA = vol.Schema(_PARCEL_FIELDS)
ADD_PARCEL_SCHEMA = vol.Schema(
    {
        **_PARCEL_FIELDS,
        vol.Optional(ATTR_CARRIER): cv.string,
        vol.Optional(ATTR_DESCRIPTION): cv.string,
        vol.Optional(ATTR_POSTCODE): cv.string,
    }
)


def _entry(call: ServiceCall) -> DoorstepConfigEntry:
    """Find the doorstep instance an action is meant for."""
    entries: list[DoorstepConfigEntry] = call.hass.config_entries.async_loaded_entries(
        DOMAIN
    )
    entry_id = call.data.get(ATTR_CONFIG_ENTRY_ID)
    if entry_id is not None:
        for entry in entries:
            if entry.entry_id == entry_id:
                return entry
        raise ServiceValidationError(f"No loaded doorstep entry with id {entry_id}")
    if len(entries) != 1:
        raise ServiceValidationError(
            f"There are {len(entries)} loaded doorstep entries; "
            f"say which one to use with {ATTR_CONFIG_ENTRY_ID}"
        )
    return entries[0]


def _coordinator(call: ServiceCall) -> DoorstepCoordinator:
    return _entry(call).runtime_data


@contextmanager
def _doorstep_errors() -> Generator[None]:
    """Report a failed request in the terms an action is expected to."""
    try:
        yield
    except (DoorstepNotFoundError, DoorstepParcelExistsError) as err:
        raise ServiceValidationError(str(err)) from err
    except DoorstepError as err:
        raise HomeAssistantError(str(err)) from err


async def _add_parcel(call: ServiceCall) -> None:
    coordinator = _coordinator(call)
    with _doorstep_errors():
        await coordinator.client.add_parcel(
            call.data[ATTR_TRACKING_NUMBER],
            carrier=call.data.get(ATTR_CARRIER),
            description=call.data.get(ATTR_DESCRIPTION),
            postcode=call.data.get(ATTR_POSTCODE),
        )
    await coordinator.async_request_refresh()


def _without_pickup_codes(value: Any) -> Any:
    """Drop the locker codes from a record of doorstep's, wherever they sit."""
    if isinstance(value, dict):
        return {
            key: _without_pickup_codes(inner)
            for key, inner in value.items()
            if key != RECORD_PICKUP_CODE
        }
    if isinstance(value, list):
        return [_without_pickup_codes(inner) for inner in value]
    return value


async def _refresh_parcel(call: ServiceCall) -> ServiceResponse:
    entry = _entry(call)
    coordinator = entry.runtime_data
    with _doorstep_errors():
        result = await coordinator.client.refresh_parcel(
            call.data[ATTR_TRACKING_NUMBER]
        )
    await coordinator.async_request_refresh()
    parcel = result.parcel
    if not entry.options.get(CONF_EXPOSE_PICKUP_CODE, False):
        parcel = _without_pickup_codes(parcel)
    return {"outcome": result.outcome, "parcel": parcel}


async def _remove_parcel(call: ServiceCall) -> None:
    coordinator = _coordinator(call)
    with _doorstep_errors():
        await coordinator.client.remove_parcel(call.data[ATTR_TRACKING_NUMBER])
    await coordinator.async_request_refresh()


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the doorstep actions, for administrators only."""
    async_register_admin_service(
        hass, DOMAIN, SERVICE_ADD_PARCEL, _add_parcel, schema=ADD_PARCEL_SCHEMA
    )
    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_REFRESH_PARCEL,
        _refresh_parcel,
        schema=PARCEL_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    async_register_admin_service(
        hass, DOMAIN, SERVICE_REMOVE_PARCEL, _remove_parcel, schema=PARCEL_SCHEMA
    )
