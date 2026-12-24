"""Einrichtung und Einstellungsmenü."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.config_entries import ConfigEntryState
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.garage.const import DOMAIN

CATEGORIES = ["general", "notifications", "tires", "fuel"]
MENU = [*CATEGORIES, "finish"]
OPTIONS = {
    "language": "de",
    "card_design": "modern",
    "sort_by_due": False,
    "reminder_time": "07:30:00",
    "lead_days": 45,
    "lead_km": 1500,
    "overdue_repeat_days": 3,
    "notify_targets": {"person.anna": "notify.mobile_app_a", "person.clara": "notify.mobile_app_c"},
    "winter_from": "11-01",
    "summer_from": "03-20",
    "tire_max_age_years": 8,
    "show_fuel": False,
    "receipt_ai_entity": "ai_task.test",
}
COMPONENT = Path(__file__).parents[1] / "custom_components" / "garage"


@pytest.fixture(autouse=True)
def _enable(enable_custom_integrations):
    yield


async def _entry(hass, options):
    async_mock_service(hass, "notify", "mobile_app_a")
    async_mock_service(hass, "notify", "mobile_app_b")
    hass.states.async_set("person.anna", "home", {"friendly_name": "Anna"})
    hass.states.async_set("person.ben", "home", {"friendly_name": "Ben"})
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.fixture
async def entry(hass):
    return await _entry(hass, OPTIONS)


async def _open(hass, entry, step):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == "menu" and result["menu_options"] == MENU
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": step})
    assert result["type"] == "form" and result["step_id"] == step
    return result


async def _save(hass, result, values):
    return await hass.config_entries.options.async_configure(result["flow_id"], values)


def _shown(result):
    """Vorbelegte Werte des Formulars. Leere Felder schickt Home Assistant nicht mit."""
    values = {
        str(key): key.description["suggested_value"] if key.description else key.default()
        for key in result["data_schema"].schema
    }
    return {key: value for key, value in values.items() if value is not None}


async def test_setup_stores_language_and_design(hass):
    assert await async_setup_component(hass, "frontend", {})
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert _shown(result) == {"language": "auto", "card_design": "classic"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"language": "en", "card_design": "modern"})
    assert result["type"] == "create_entry"
    assert result["options"] == {"language": "en", "card_design": "modern"}


@pytest.mark.parametrize("step", CATEGORIES)
async def test_saving_unchanged_keeps_every_setting(hass, entry, step):
    """Auch bestehende Installationen: jede Kategorie zeigt die gespeicherten Werte und verliert keine anderen."""
    result = await _open(hass, entry, step)
    result = await _save(hass, result, _shown(result))
    assert result["type"] == "menu"
    assert dict(entry.options) == OPTIONS


async def test_defaults_do_not_change_what_applies(hass):
    """Ohne gespeicherte Einstellungen darf bloßes Speichern nichts verändern."""
    entry = await _entry(hass, {})
    before = hass.data[DOMAIN].settings_view()
    for step in CATEGORIES:
        result = await _open(hass, entry, step)
        await _save(hass, result, _shown(result))
    assert hass.data[DOMAIN].settings_view() == before


async def test_several_categories_in_one_dialog(hass, entry):
    """Nach jeder Kategorie zurück ins Menü, jede ist sofort gespeichert."""
    configure = hass.config_entries.options.async_configure
    flow_id = (await _open(hass, entry, "general"))["flow_id"]

    result = await configure(flow_id, {"language": "en", "card_design": "classic", "sort_by_due": True})
    assert result["type"] == "menu" and result["menu_options"] == MENU
    await hass.async_block_till_done()
    expected = {**OPTIONS, "language": "en", "card_design": "classic", "sort_by_due": True}
    assert dict(entry.options) == expected  # auch wenn der Dialog jetzt mit dem X geschlossen wird

    result = await configure(flow_id, {"next_step_id": "notifications"})
    assert "Phone of Anna" in _shown(result)  # die eben gewählte Sprache gilt schon
    result = await configure(flow_id, {**_shown(result), "lead_days": 10})
    assert result["type"] == "menu"

    result = await configure(flow_id, {"next_step_id": "finish"})
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert dict(entry.options) == {**expected, "lead_days": 10}
    assert entry.state is ConfigEntryState.LOADED


async def test_change_reaches_the_card_without_reload(hass, entry):
    mgr = hass.data[DOMAIN]
    result = await _open(hass, entry, "notifications")
    await _save(hass, result, {**_shown(result), "lead_days": 10.0, "reminder_time": "18:15:00"})
    await hass.async_block_till_done()
    assert hass.data[DOMAIN] is mgr
    settings = mgr.snapshot()["settings"]
    assert settings["lead_days"] == 10 and settings["reminder_time"] == "18:15"


async def test_phones(hass, entry):
    result = await _open(hass, entry, "notifications")
    values = _shown(result)
    assert values["Handy von Anna"] == "notify.mobile_app_a"
    assert "Handy von Ben" not in values
    del values["Handy von Anna"]  # geleert = keine Benachrichtigung
    values["Handy von Ben"] = "mobile_app_b"  # selbst eingetippt, ohne „notify.“
    await _save(hass, result, values)
    # Clara gibt es gerade nicht als Person, ihr Handy bleibt trotzdem gespeichert
    assert entry.options["notify_targets"] == {"person.ben": "notify.mobile_app_b", "person.clara": "notify.mobile_app_c"}
    assert set(entry.options) == set(OPTIONS)


async def test_tire_dates(hass, entry):
    result = await _open(hass, entry, "tires")
    values = {**_shown(result), "summer_from_month": "04", "summer_from_day": 31}
    result = await _save(hass, result, values)
    assert result["type"] == "form" and result["errors"] == {"summer_from_day": "invalid_day"}
    assert dict(entry.options) == OPTIONS
    result = await _save(hass, result, {**values, "summer_from_day": 5})
    assert result["type"] == "menu"
    assert dict(entry.options) == {**OPTIONS, "summer_from": "04-05"}


async def test_receipt_ai_can_be_switched_off(hass, entry):
    result = await _open(hass, entry, "fuel")
    await _save(hass, result, {"show_fuel": True})
    assert hass.data[DOMAIN].receipt_ai_entity == ""
    assert dict(entry.options) == {**OPTIONS, "show_fuel": True, "receipt_ai_entity": ""}


@pytest.mark.parametrize("language", ["de", "en"])
async def test_every_field_has_a_text(hass, entry, language):
    texts = json.loads((COMPONENT / "translations" / f"{language}.json").read_text(encoding="utf-8"))
    steps = texts["options"]["step"]
    assert list(steps["init"]["menu_options"]) == MENU
    for step in CATEGORIES:
        fields = {name for name in _shown(await _open(hass, entry, step)) if not name.startswith("Handy von")}
        assert fields == set(steps[step]["data"])
        assert set(steps[step].get("data_description", {})) <= fields
    assert len(texts["selector"]["month"]["options"]) == 12


def test_cog_leads_to_the_settings():
    js = (COMPONENT / "frontend" / "garage-card.js").read_text(encoding="utf-8")
    assert "/config/integrations/integration/garage" in js
    assert "save_settings" not in js
