"""Tests for serving and registering the dashboard card."""

from __future__ import annotations

import json
import shutil
import subprocess
from http import HTTPStatus
from pathlib import Path

import pytest
from homeassistant.components.lovelace import LovelaceData
from homeassistant.components.lovelace.const import LOVELACE_DATA, MODE_STORAGE
from homeassistant.components.lovelace.dashboard import LovelaceStorage
from homeassistant.components.lovelace.resources import ResourceStorageCollection
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.doorstep.card import (
    async_register_card,
    async_unregister_card,
)
from custom_components.doorstep.const import DOMAIN

CARD_URL = "/doorstep/doorstep-parcels-card.js"


async def test_the_card_is_served(
    hass: HomeAssistant, hass_client: ClientSessionGenerator
) -> None:
    assert await async_setup_component(hass, DOMAIN, {})
    client = await hass_client()

    response = await client.get(CARD_URL)

    assert response.status == HTTPStatus.OK
    assert response.content_type == "text/javascript"
    assert 'customElements.define("doorstep-parcels-card"' in await response.text()


def _dashboard_resources(hass: HomeAssistant) -> ResourceStorageCollection:
    resources = ResourceStorageCollection(hass, LovelaceStorage(hass, None))
    hass.data[LOVELACE_DATA] = LovelaceData(
        resource_mode=MODE_STORAGE,
        dashboards={},
        resources=resources,
        yaml_dashboards={},
    )
    return resources


async def test_the_card_is_listed_once_and_follows_the_version(
    hass: HomeAssistant,
) -> None:
    resources = _dashboard_resources(hass)
    stale = await resources.async_create_item(
        {"res_type": "module", "url": f"{CARD_URL}?v=0.0.1"}
    )

    await async_register_card(hass)
    await async_register_card(hass)

    assert resources.async_items() == [
        {"id": stale["id"], "type": "module", "url": f"{CARD_URL}?v=0.2.5"}
    ]


async def test_the_card_is_taken_off_the_list_again(hass: HomeAssistant) -> None:
    resources = _dashboard_resources(hass)
    other = await resources.async_create_item(
        {"res_type": "module", "url": "/local/other-card.js"}
    )
    await async_register_card(hass)

    await async_unregister_card(hass)

    assert resources.async_items() == [other]


async def test_registering_without_dashboards_does_nothing(hass: HomeAssistant) -> None:
    await async_register_card(hass)
    await async_unregister_card(hass)


CARD_PATH = (
    Path(__file__).resolve().parent.parent
    / "custom_components"
    / "doorstep"
    / "www"
    / "doorstep-parcels-card.js"
)

_CARD_HARNESS = """
const fs = require("node:fs");
const vm = require("node:vm");

const [cardPath, urlsJson] = process.argv.slice(1);
const urls = JSON.parse(urlsJson);
const registry = new Map();

class HTMLElement {
  attachShadow() {
    this.shadowRoot = { replaceChildren() {} };
  }
}

const context = {
  HTMLElement,
  URL,
  Intl,
  navigator: { language: "en" },
  window: {},
  customElements: {
    get: (name) => registry.get(name),
    define: (name, cls) => registry.set(name, cls),
  },
  document: {
    createElement: (tag) => ({
      tagName: tag,
      children: [],
      append(...items) {
        this.children.push(...items);
      },
    }),
  },
};

vm.runInNewContext(fs.readFileSync(cardPath, "utf8"), context);
const Card = registry.get("doorstep-parcels-card");
const card = new Card();

const results = urls.map((tracking_url) => {
  const row = card._parcel({
    tracking_number: "JD2",
    status: "on_its_way",
    carrier: "dhl",
    description: null,
    merchant: null,
    tracking_url,
    expected_arrival: null,
    overdue: false,
    delivered_at: null,
    pickup: null,
  });
  return {
    tag: row.tagName,
    href: row.href ?? null,
    target: row.target ?? null,
    rel: row.rel ?? null,
  };
});

process.stdout.write(JSON.stringify(results));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_card_only_links_http_and_https_tracking_urls() -> None:
    cases = [
        (
            "https://www.dhl.com/en/express/tracking.html?AWB=JD2",
            "https://www.dhl.com/en/express/tracking.html?AWB=JD2",
        ),
        ("http://example.com/track", "http://example.com/track"),
        ("HTTPS://EXAMPLE.COM/Track", "https://example.com/Track"),
        ("javascript:alert(1)", None),
        ("JAVASCRIPT:alert(1)", None),
        ("  javascript:alert(1)", None),
        ("java\nscript:alert(1)", None),
        ("data:text/html,<script>alert(1)</script>", None),
        ("vbscript:msgbox(1)", None),
        ("file:///etc/passwd", None),
        ("/relative/path", None),
        ("//evil.example/track", None),
        ("not a url", None),
        ("http://", None),
        ("https:", None),
        ("", None),
        (None, None),
    ]
    proc = subprocess.run(
        [
            "node",
            "-e",
            _CARD_HARNESS,
            str(CARD_PATH),
            json.dumps([u for u, _ in cases]),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    results = json.loads(proc.stdout)

    expected = [
        {
            "tag": "a" if href is not None else "div",
            "href": href,
            "target": "_blank" if href is not None else None,
            "rel": "noopener noreferrer" if href is not None else None,
        }
        for _, href in cases
    ]
    assert results == expected
