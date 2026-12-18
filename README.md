# Doorstep for Home Assistant

A [Home Assistant](https://www.home-assistant.io/) custom integration for
[doorstep](https://github.com/jelmer/doorstep), the parcel dashboard and
carrier-tracking poller built on top of
[mailsift](https://github.com/jelmer/mailsift).

It reads doorstep's JSON API every five minutes and exposes what the
dashboard shows as sensors, plus an event entity that fires when a parcel
changes status. Actions add, refresh and remove parcels.

## Entities

| Entity | What |
| --- | --- |
| In transit | Parcels on their way: not delivered, returned or of unknown status |
| Out for delivery | Parcels in transit that are out for delivery |
| Arriving today | Parcels in transit whose expected arrival date is today |
| Overdue | Parcels in transit whose expected arrival date has passed |
| Awaiting collection | Parcels waiting at a locker or parcel shop |
| Problem | Parcels in transit that the carrier reports a problem with |
| Status unknown | Parcels doorstep has no trustworthy status for |
| Recently delivered | Delivered parcels doorstep still lists, 90 days by default |
| Delivered | Delivered parcels, over every record doorstep has |
| Total parcels | Every record doorstep has |
| Parcel update | Event entity; fires when a parcel appears or changes status |

The first eight sensors list the parcels they count in a `parcels`
attribute, each with its tracking number, status, carrier, description,
merchant, tracking URL, expected arrival date and delivery time. That
attribute is kept out of the recorder.

A parcel waiting to be collected also has a `pickup` with its `location`,
`available_from` and `available_through`. This needs a doorstep that
reports pickups in `/api/parcels`; with an older one "Awaiting collection"
stays at zero.

The `code` that opens the locker is left out unless you turn on "Expose
pickup codes" under "Configure" on the integration's entry. See
[Pickup codes](#pickup-codes) for what that exposes.

doorstep shows a parcel as `Unknown` once it has gone a long time without
news, and such a parcel never leaves its "in transit" list. Here those are
counted under "Status unknown" only, so the other sensors can get back to
zero.

The statuses are doorstep's own: `scheduled`, `on_its_way`,
`out_for_delivery`, `delivered`, `returned`, `problem` and `unknown`.

### Parcel updates

The event type of `event.doorstep_parcel_update` is the status the parcel
moved to. The parcel's details are attributes of the event, along with
`previous_status`, which is empty for a parcel that was not there before.

Parcels that are already there when the integration is first set up do not
fire. The status last reported for each parcel is stored, so a change that
happens while Home Assistant is not running fires on the first poll after
it has started, which can be up to five minutes later.

For notifications on a phone running the Home Assistant app there is a
blueprint: pick the statuses to hear about and the device to notify.
[Import it](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fjelmer%2Fhomeassistant-doorstep%2Fblob%2Fmaster%2Fblueprints%2Fautomation%2Fdoorstep%2Fparcel_notification.yaml),
or use the URL of
`blueprints/automation/doorstep/parcel_notification.yaml` in this
repository under Settings > Automations & scenes > Blueprints.

For anything else, trigger on the entity yourself:

    automation:
      - alias: Announce parcels that are out for delivery
        triggers:
          - trigger: state
            entity_id: event.doorstep_parcel_update
            not_from: unavailable
        conditions:
          - condition: state
            entity_id: event.doorstep_parcel_update
            attribute: event_type
            state: out_for_delivery
        actions:
          - action: notify.notify
            data:
              message: >-
                {{ trigger.to_state.attributes.description
                   or trigger.to_state.attributes.tracking_number }}
                is out for delivery with
                {{ trigger.to_state.attributes.carrier }}.

## Dashboard card

The integration comes with a card that lists the parcels of any of the
sensors above:

    type: custom:doorstep-parcels-card
    entity: sensor.doorstep_in_transit
    delivered_entity: sensor.doorstep_recently_delivered
    title: Parcels
    max_items: 10

Only `entity` is required. `delivered_entity` adds a second list under
the first, and `max_items` caps each list. Each row shows the status,
carrier, due or delivery date and any collection details, and links to
the carrier's tracking page. The card's text is in English only.

The card is added to the dashboard resources when the integration is set
up, and shows up in the card picker after a browser reload. If you keep
your resources in YAML, add it yourself:

    resources:
      - url: /doorstep/doorstep-parcels-card.js
        type: module

## Actions

| Action | What |
| --- | --- |
| `doorstep.add_parcel` | File a new parcel, on its way |
| `doorstep.refresh_parcel` | Have doorstep poll the carrier for a parcel now |
| `doorstep.remove_parcel` | Delete a parcel's record, history included |

All three take a `tracking_number`, and a `config_entry_id` that is only
needed when more than one doorstep is set up. Only administrators can call
them; automations and scripts can too, as those do not run as a user.

`add_parcel` also takes an optional `carrier`, `description` and
`postcode`. The carrier is the id doorstep knows it by, such as `dhl`,
`dpd`, `postnl`, `royal-mail` or `ups`; a parcel without one is not polled.
The action's form offers the carriers doorstep's own form does, and takes
any other id as typed.
DPD and PostNL need the postcode to look a parcel up. Adding a tracking
number doorstep already has is refused rather than replacing the record;
that needs a doorstep that honours `If-None-Match` to be watertight
against mailsift filing the same parcel at the same moment.

`refresh_parcel` returns doorstep's `outcome` (`updated`, `unchanged`,
`no_record`, `no_carrier`, `carrier_not_configured` or `postcode_required`)
and the parcel's record as it is afterwards. Pickup codes are left out of
that record unless "Expose pickup codes" is on for the entry:

    actions:
      - action: doorstep.refresh_parcel
        data:
          tracking_number: JD014600006281234567
        response_variable: refreshed

## Installation

### HACS

1. Search for "Doorstep" in HACS and install it
2. Restart Home Assistant

If it does not show up in the search, add this repository as a custom
repository in HACS first, with the category "Integration".

### Manual

Copy the `custom_components/doorstep` directory into the
`custom_components` directory of your Home Assistant configuration and
restart Home Assistant.

## Configuration

Go to Settings > Devices & Services > Add Integration, search for
"Doorstep" and enter the URL of the dashboard, e.g. `http://localhost:8080`.
Include the base path if doorstep is mounted under one. If doorstep moves,
"Reconfigure" on the integration's entry changes the URL in place.

Home Assistant has to be able to reach doorstep over HTTP, so a doorstep
that only listens on a unix socket needs a reverse proxy in front of it.

doorstep has no authentication of its own. If the proxy asks for HTTP
basic auth, enter the username and password along with the URL; they are
left empty otherwise. When they stop being accepted Home Assistant asks
for new ones.

The diagnostics download for the entry holds what the last poll fetched,
with tracking numbers, tracking URLs, descriptions, merchants, pickup
locations and pickup codes redacted.

### Pickup codes

A pickup code opens the locker with the parcel in it, so by default it
stays out of Home Assistant's state. "Expose pickup codes" under
"Configure" on the integration's entry adds it as `code` to the `pickup`
of each parcel, in the `parcels` attribute of the sensors and in the
attributes of the parcel update event. The dashboard card then shows it
too, and `doorstep.refresh_parcel` returns the parcel's record with its
codes in.

With the option on:

- every user of the Home Assistant instance can read the code, whether or
  not they are an administrator, as can anything else with access to
  states: automations, templates, other integrations and API tokens
- the parcel update event's attributes are written to the recorder, so the
  code of a parcel that was waiting when its status changed stays in the
  history until the recorder purges it, 10 days by default. The sensors'
  `parcels` attribute is not recorded.

## Development

    uv venv
    uv pip install --group dev
    .venv/bin/pytest

## Licence

Apache-2.0.
