"""Tests der Home-Assistant-Anbindung (Einrichtung, Sensoren, Dienste, Erinnerungen, Speicherung)."""
from datetime import datetime, timedelta

import pytest

pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events, async_mock_service

from custom_components.garage.const import CONF_NOTIFY, CONF_REMINDER_TIME, DOMAIN, EVENT_REMINDER


@pytest.fixture(autouse=True)
def _enable(enable_custom_integrations):
    yield


async def setup_entry(hass, options=None):
    hass.states.async_set("person.till", "home", {"friendly_name": "Till"})
    entry = MockConfigEntry(
        domain=DOMAIN, data={},
        options={CONF_REMINDER_TIME: "00:00:00", CONF_NOTIFY: {"person.till": "notify.mobile_app_till"}, **(options or {})},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def iso(days):
    return (dt_util.now().date() + timedelta(days=days)).isoformat()


def entity_id(hass, entry, vehicle_id, key, domain="sensor"):
    registry = er.async_get(hass)
    return registry.async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{vehicle_id}_{key}")


async def add_vehicle(hass, **data):
    mgr = hass.data[DOMAIN]
    vid = mgr.save_vehicle({"name": "Passat", "plate": "MEI TJ 923", "persons": ["person.till"], **data})
    await hass.async_block_till_done()  # Entitäten werden per Neuladen angelegt
    return vid


async def test_setup_and_unload(hass):
    entry = await setup_entry(hass)
    assert DOMAIN in hass.data
    assert hass.services.has_service(DOMAIN, "set_odometer") and hass.services.has_service(DOMAIN, "complete_item")
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert DOMAIN not in hass.data


async def test_vehicle_creates_device_and_entities(hass):
    entry = await setup_entry(hass)
    vid = await add_vehicle(
        hass, odometer=100000,
        tuv={"due_date": iso(10)},
        insurance={"enabled": True, "limit_km": 15000, "start_date": iso(-100), "start_km": 98000},
    )
    mgr = hass.data[DOMAIN]
    assert vid in mgr.vehicles
    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, f"{entry.entry_id}_{vid}")})
    assert device and device.name == "Passat"
    odo = hass.states.get(entity_id(hass, entry, vid, "odometer"))
    assert odo.state == "100000" and odo.attributes["unit_of_measurement"] == "km"
    nxt = hass.states.get(entity_id(hass, entry, vid, "next_due"))
    assert nxt.state == "10" and nxt.attributes["status"] == "soon"
    attention = hass.states.get(entity_id(hass, entry, vid, "attention"))
    assert attention.state == "1" and attention.attributes["soon"] == ["tuv"]
    ins = hass.states.get(entity_id(hass, entry, vid, "insurance_remaining"))
    assert ins.state == "13000" and ins.attributes["used"] == 2000
    problem = hass.states.get(entity_id(hass, entry, vid, "needs_attention", "binary_sensor"))
    assert problem.state == "on"


async def test_no_insurance_sensor_when_disabled(hass):
    entry = await setup_entry(hass)
    vid = await add_vehicle(hass, odometer=1)
    assert entity_id(hass, entry, vid, "insurance_remaining") is None
    assert hass.states.get(entity_id(hass, entry, vid, "needs_attention", "binary_sensor")).state == "off"


async def test_data_survives_reload(hass):
    entry = await setup_entry(hass)
    vid = await add_vehicle(hass, odometer=5000, tuv={"due_date": iso(200)})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    vehicle = hass.data[DOMAIN].vehicles[vid]
    assert vehicle["odometer"] == 5000 and vehicle["tuv"]["due_date"] == iso(200)


async def test_websocket_flow(hass, hass_ws_client):
    entry = await setup_entry(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "garage/save_vehicle", "vehicle": {"name": "Golf", "odometer": 70000, "tuv": {"due_date": iso(-3)}}})
    result = await client.receive_json()
    assert result["success"]
    vid = result["result"]["id"]
    await hass.async_block_till_done()

    await client.send_json({"id": 2, "type": "garage/save_vehicle", "vehicle": {"name": "  "}})
    assert (await client.receive_json())["success"] is False  # Name fehlt

    await client.send_json({"id": 3, "type": "garage/set_odometer", "vehicle_id": vid, "km": 70250})
    assert (await client.receive_json())["success"]
    assert hass.data[DOMAIN].vehicles[vid]["odometer"] == 70250

    await client.send_json({"id": 4, "type": "garage/complete", "vehicle_id": vid, "item_id": "tuv", "date": iso(0)})
    assert (await client.receive_json())["success"]
    tuv = hass.data[DOMAIN].vehicles[vid]["tuv"]
    assert tuv["due_date"] > iso(700)  # +24 Monate

    await client.send_json({"id": 5, "type": "garage/complete", "vehicle_id": "nope", "item_id": "tuv"})
    assert (await client.receive_json())["success"] is False

    await client.send_json({"id": 6, "type": "garage/subscribe"})
    assert (await client.receive_json())["success"]
    event = await client.receive_json()
    assert event["event"]["vehicles"][0]["name"] == "Golf" and event["event"]["vehicles"][0]["items"]

    await client.send_json({"id": 7, "type": "garage/delete_vehicle", "vehicle_id": vid})
    while True:  # zwischendurch kommen Ereignisse des Abos
        message = await client.receive_json()
        if message["type"] == "result" and message["id"] == 7:
            break
    assert message["success"]
    await hass.async_block_till_done()
    assert entity_id(hass, entry, vid, "odometer") is None
    assert dr.async_get(hass).async_get_device(identifiers={(DOMAIN, f"{entry.entry_id}_{vid}")}) is None


async def test_odometer_helper_two_way(hass):
    assert await async_setup_component(hass, "input_number", {"input_number": {"km": {"min": 0, "max": 1000000, "initial": 90000, "step": 1}}})
    await setup_entry(hass)
    vid = await add_vehicle(hass, odometer_entity="input_number.km")
    mgr = hass.data[DOMAIN]
    assert mgr.vehicles[vid]["odometer"] == 90000  # vom Helfer übernommen

    hass.states.async_set("input_number.km", "90500")  # jemand ändert den Helfer
    await hass.async_block_till_done()
    assert mgr.vehicles[vid]["odometer"] == 90500

    await hass.services.async_call(DOMAIN, "set_odometer", {"vehicle": "mei tj 923", "km": 91000}, blocking=True)
    assert mgr.vehicles[vid]["odometer"] == 91000
    assert float(hass.states.get("input_number.km").state) == 91000  # in den Helfer zurückgeschrieben


async def test_complete_service_via_service_call(hass):
    await setup_entry(hass)
    vid = await add_vehicle(
        hass, odometer=100000,
        service={"enabled": True, "due_date": iso(-1), "due_km": 99000, "interval_months": 12, "interval_km": 15000},
        custom=[{"id": "oel", "name": "Ölwechsel", "due_date": iso(-2)}],
    )
    mgr = hass.data[DOMAIN]
    await hass.services.async_call(
        DOMAIN, "complete_item", {"vehicle": "Passat", "item": "Service", "km": 100200, "note": "Inspektion"}, blocking=True
    )
    service = mgr.vehicles[vid]["service"]
    assert service["due_km"] == 115200 and service["due_date"] > iso(360)
    assert mgr.history[-1]["note"] == "Inspektion"
    await hass.services.async_call(DOMAIN, "complete_item", {"vehicle": "Passat", "item": "ölwechsel", "next_date": iso(90)}, blocking=True)
    assert mgr.vehicles[vid]["custom"][0]["due_date"] == iso(90)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "complete_item", {"vehicle": "Passat", "item": "gibtsnicht"}, blocking=True)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "set_odometer", {"vehicle": "Trabant", "km": 1}, blocking=True)


async def test_tires_and_insurance_completion(hass):
    await setup_entry(hass)
    vid = await add_vehicle(
        hass, odometer=1000,
        tires={"enabled": True, "current": "summer"},
        insurance={"enabled": True, "limit_km": 10000, "start_date": iso(-30), "start_km": 0, "track_change": True, "cancel_md": "11-30"},
    )
    mgr = hass.data[DOMAIN]
    await hass.services.async_call(DOMAIN, "complete_item", {"vehicle": "Passat", "item": "Reifen"}, blocking=True)
    assert mgr.vehicles[vid]["tires"]["current"] == "winter"
    await hass.services.async_call(DOMAIN, "complete_item", {"vehicle": "Passat", "item": "Versicherung"}, blocking=True)
    assert mgr.vehicles[vid]["insurance"]["change_ack"]


async def test_reminders_soon_then_overdue(hass, freezer):
    notify = async_mock_service(hass, "notify", "mobile_app_till")
    events = async_capture_events(hass, EVENT_REMINDER)
    await setup_entry(hass)
    vid = await add_vehicle(hass, odometer=1000, tuv={"due_date": iso(10)})
    mgr = hass.data[DOMAIN]
    await hass.async_block_till_done()
    # Beim Anlegen (Neuladen) läuft die Wartung und erinnert sofort
    assert len(notify) == 1
    message = notify[-1].data
    assert "Passat" in message["title"] and ("Inspection" in message["title"] or "TÜV" in message["title"])
    assert "10 days" in message["message"] or "10 Tagen" in message["message"]
    assert events[-1].data["kind"] == "soon"

    await mgr.async_maintenance()  # nicht doppelt
    assert len(notify) == 1
    calls_before = 0

    mgr.vehicles[vid]["tuv"]["due_date"] = iso(-2)
    await mgr.async_maintenance()
    assert len(notify) == calls_before + 2 and events[-1].data["kind"] == "overdue"
    await mgr.async_maintenance()
    assert len(notify) == calls_before + 2  # erst nach 7 Tagen wieder

    freezer.tick(timedelta(days=7))
    await mgr.async_maintenance()
    assert len(notify) == calls_before + 3

    await hass.services.async_call(DOMAIN, "complete_item", {"vehicle": "Passat", "item": "TÜV"}, blocking=True)
    assert mgr.vehicles[vid]["notified"] == {}  # nächster Zyklus darf wieder erinnern


async def test_reminder_waits_for_reminder_time(hass, freezer):
    def local(hour):
        return dt_util.as_utc(datetime(2026, 12, 17, hour, 0, tzinfo=dt_util.DEFAULT_TIME_ZONE))

    notify = async_mock_service(hass, "notify", "mobile_app_till")
    freezer.move_to(local(8))
    await setup_entry(hass, {CONF_REMINDER_TIME: "09:00:00"})
    await add_vehicle(hass, odometer=1, tuv={"due_date": iso(5)})
    await hass.data[DOMAIN].async_maintenance()
    assert len(notify) == 0  # 08:00, die Erinnerung kommt erst um 09:00

    freezer.move_to(local(10))
    await hass.data[DOMAIN].async_maintenance()
    assert len(notify) == 1


async def test_unset_items_do_not_notify_and_input_is_cleaned(hass):
    notify = async_mock_service(hass, "notify", "mobile_app_till")
    await setup_entry(hass)
    vid = await add_vehicle(
        hass, odometer="12.7", est_year_km="abc",
        tuv={"due_date": "kein-datum", "interval_months": "999"},
        service={"due_km": "-5", "interval_km": ""},
        insurance={"enabled": True, "limit_km": "15000", "cancel_md": "13-45"},
        custom=[{"name": "  "}, {"name": "Ölwechsel", "due_date": iso(400)}],
    )
    vehicle = hass.data[DOMAIN].vehicles[vid]
    assert vehicle["odometer"] == 13 and vehicle["est_year_km"] is None
    assert vehicle["tuv"]["due_date"] is None and vehicle["tuv"]["interval_months"] == 24
    assert vehicle["service"]["due_km"] is None
    assert vehicle["insurance"]["cancel_md"] == "11-30"  # ungültiger Tag -> Standard
    assert [c["name"] for c in vehicle["custom"]] == ["Ölwechsel"]
    await hass.data[DOMAIN].async_maintenance()
    assert len(notify) == 0  # nichts eingetragen = nichts fällig


async def test_insurance_mileage_reminder(hass):
    notify = async_mock_service(hass, "notify", "mobile_app_till")
    await setup_entry(hass)
    vid = await add_vehicle(
        hass, odometer=14000, tuv={"enabled": False}, service={"enabled": False},
        insurance={"enabled": True, "limit_km": 15000, "start_date": iso(-100), "start_km": 0, "track_change": False},
    )
    mgr = hass.data[DOMAIN]
    await mgr.async_maintenance()
    assert any("Jahreslaufleistung" in c.data["title"] or "mileage" in c.data["title"] for c in notify)
    mgr.vehicles[vid]["odometer"] = 16000
    await mgr.async_maintenance()
    assert any("überschritten" in c.data["title"] or "exceeded" in c.data["title"] for c in notify)


async def test_insurance_year_rolls_over(hass):
    await setup_entry(hass)
    vid = await add_vehicle(
        hass, odometer=20000, tuv={"enabled": False}, service={"enabled": False},
        insurance={"enabled": True, "limit_km": 15000, "start_date": iso(-370), "start_km": 5000, "track_change": False},
    )
    mgr = hass.data[DOMAIN]
    await mgr.async_maintenance()
    ins = mgr.vehicles[vid]["insurance"]
    assert ins["start_date"] > iso(-370) and ins["start_km"] is not None
