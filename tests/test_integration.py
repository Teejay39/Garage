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

from custom_components.garage.logic import month_end
from custom_components.garage.const import CONF_NOTIFY, CONF_REMINDER_TIME, DOMAIN, EVENT_REMINDER


@pytest.fixture(autouse=True)
def _enable(enable_custom_integrations):
    yield


async def preload_frontend(hass):
    """Frontend und seine Abhängigkeiten laden, bevor der HTTP-Server läuft.

    Meldet sich ein Test per hass_ws_client an, bevor die Integration eingerichtet wird, kann der HTTP-Server
    schon gestartet sein, wenn die Frontend-Komponenten ihre Routen anlegen ("Cannot register a resource
    into frozen router"). Je nach Tempo des Rechners klappt das oder nicht.
    """
    assert await async_setup_component(hass, "frontend", {})


async def setup_entry(hass, options=None):
    hass.states.async_set("person.alex", "home", {"friendly_name": "Alex"})
    entry = MockConfigEntry(
        domain=DOMAIN, data={},
        options={CONF_REMINDER_TIME: "00:00:00", CONF_NOTIFY: {"person.alex": "notify.mobile_app_alex"}, **(options or {})},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def iso(days):
    return (dt_util.now().date() + timedelta(days=days)).isoformat()


def mend(days):
    """Der TÜV hängt am Monat: Monatsende des Tages heute + days."""
    return month_end(dt_util.now().date() + timedelta(days=days)).isoformat()


FROZEN = "2026-12-10 20:00:00+00:00"  # 12:00 Uhr Ortszeit im Test, Monatsende = 31.12. (21 Tage)


def entity_id(hass, entry, vehicle_id, key, domain="sensor"):
    registry = er.async_get(hass)
    return registry.async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{vehicle_id}_{key}")


async def add_vehicle(hass, **data):
    mgr = hass.data[DOMAIN]
    vid = mgr.save_vehicle({"name": "Passat", "plate": "AB CD 123", "persons": ["person.alex"], **data})
    await hass.async_block_till_done()  # Entitäten werden per Neuladen angelegt
    return vid


async def test_setup_and_unload(hass):
    entry = await setup_entry(hass)
    assert DOMAIN in hass.data
    assert hass.services.has_service(DOMAIN, "set_odometer") and hass.services.has_service(DOMAIN, "complete_item")
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert DOMAIN not in hass.data


async def test_vehicle_creates_device_and_entities(hass, freezer):
    freezer.move_to(FROZEN)
    entry = await setup_entry(hass)
    vid = await add_vehicle(
        hass, odometer=100000,
        tuv={"due_date": "2026-12-05"},  # Datum im Monat -> Ende des Monats
        insurance={"enabled": True, "limit_km": 15000, "start_date": iso(-100), "start_km": 98000},
    )
    mgr = hass.data[DOMAIN]
    assert vid in mgr.vehicles
    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, f"{entry.entry_id}_{vid}")})
    assert device and device.name == "Passat"
    odo = hass.states.get(entity_id(hass, entry, vid, "odometer"))
    assert odo.state == "100000" and odo.attributes["unit_of_measurement"] == "km"
    nxt = hass.states.get(entity_id(hass, entry, vid, "next_due"))
    assert nxt.state == "21" and nxt.attributes["status"] == "soon"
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
    assert vehicle["odometer"] == 5000 and vehicle["tuv"]["due_date"] == mend(200)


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

    await client.send_json({"id": 70, "type": "garage/export_csv", "vehicle_id": vid, "kind": "history"})
    while True:
        message = await client.receive_json()
        if message["type"] == "result" and message["id"] == 70:
            break
    assert message["success"] and message["result"]["filename"].startswith("garage-Golf-") and "Date" in message["result"]["csv"]
    await client.send_json({"id": 71, "type": "garage/export_csv", "vehicle_id": "nope", "kind": "fuel"})
    while True:
        message = await client.receive_json()
        if message["type"] == "result" and message["id"] == 71:
            break
    assert message["success"] is False

    await client.send_json({"id": 72, "type": "garage/delete_vehicle", "vehicle_id": vid})
    while True:  # zwischendurch kommen Ereignisse des Abos
        message = await client.receive_json()
        if message["type"] == "result" and message["id"] == 72:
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

    await hass.services.async_call(DOMAIN, "set_odometer", {"vehicle": "ab cd 123", "km": 91000}, blocking=True)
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
    freezer.move_to(FROZEN)
    notify = async_mock_service(hass, "notify", "mobile_app_alex")
    events = async_capture_events(hass, EVENT_REMINDER)
    await setup_entry(hass)
    vid = await add_vehicle(hass, odometer=1000, tuv={"due_date": "2026-12"})
    mgr = hass.data[DOMAIN]
    await hass.async_block_till_done()
    # Beim Anlegen (Neuladen) läuft die Wartung und erinnert sofort
    assert len(notify) == 1
    message = notify[-1].data
    assert "Passat" in message["title"] and ("Inspection" in message["title"] or "TÜV" in message["title"])
    assert "December 2026" in message["message"] or "Dezember 2026" in message["message"]
    assert "21" in message["message"]
    assert events[-1].data["kind"] == "soon"

    await mgr.async_maintenance()  # nicht doppelt
    assert len(notify) == 1
    calls_before = 0

    mgr.vehicles[vid]["tuv"]["due_date"] = "2026-11-30"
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

    notify = async_mock_service(hass, "notify", "mobile_app_alex")
    freezer.move_to(local(8))
    await setup_entry(hass, {CONF_REMINDER_TIME: "09:00:00"})
    await add_vehicle(hass, odometer=1, tuv={"due_date": iso(5)})
    await hass.data[DOMAIN].async_maintenance()
    assert len(notify) == 0  # 08:00, die Erinnerung kommt erst um 09:00

    freezer.move_to(local(10))
    await hass.data[DOMAIN].async_maintenance()
    assert len(notify) == 1


async def test_unset_items_do_not_notify_and_input_is_cleaned(hass):
    notify = async_mock_service(hass, "notify", "mobile_app_alex")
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
    notify = async_mock_service(hass, "notify", "mobile_app_alex")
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


async def test_settings_via_websocket(hass, hass_ws_client):
    entry = await setup_entry(hass)
    mgr = hass.data[DOMAIN]
    client = await hass_ws_client(hass)

    async def send(msg_id, settings):
        await client.send_json({"id": msg_id, "type": "garage/save_settings", "settings": settings})
        while True:  # zwischendurch kommen Ereignisse
            message = await client.receive_json()
            if message["type"] == "result" and message["id"] == msg_id:
                return message

    view = mgr.settings_view()
    assert view["reminder_time"] == "00:00" and view["winter_from"] == "10-15" and view["lead_days"] == 30

    result = await send(1, {
        "language": "en", "lead_days": "45", "lead_km": 1500, "reminder_time": "07:30",
        "overdue_repeat_days": "3", "winter_from": "11-1", "summer_from": "03-20",
        "notify": {"person.alex": "mobile_app_alex", "person.gibtsnicht": "notify.x"},
    })
    assert result["success"]
    await hass.async_block_till_done()
    assert hass.data[DOMAIN] is mgr  # kein Neuladen nötig
    options = entry.options
    assert options["language"] == "en" and options["lead_days"] == 45 and options["lead_km"] == 1500
    assert options["reminder_time"] == "07:30:00" and options["overdue_repeat_days"] == 3
    assert options["winter_from"] == "11-01" and options["summer_from"] == "03-20"
    assert options[CONF_NOTIFY] == {"person.alex": "notify.mobile_app_alex"}  # Dienst ergänzt, Unbekannte entfernt
    view = mgr.settings_view()
    assert view["reminder_time"] == "07:30" and mgr.snapshot()["settings"]["lead_days"] == 45

    # Ungültige Werte werden abgelehnt und ändern nichts
    for bad in ({"winter_from": "13-45"}, {"reminder_time": "abc"}, {"lead_days": 0}, {"language": "xx"}, {"overdue_repeat_days": -1}):
        result = await send(2, bad)
        assert result["success"] is False, bad
    assert entry.options["winter_from"] == "11-01" and entry.options["lead_days"] == 45

    # Sortierung der Karte: standardmäßig "Nächstes zuerst", abschaltbar
    assert mgr.settings_view()["sort_by_due"] is True
    assert (await send(4, {"sort_by_due": False}))["success"]
    assert entry.options["sort_by_due"] is False and mgr.snapshot()["settings"]["sort_by_due"] is False
    assert (await send(5, {"sort_by_due": "nein"}))["success"] is False
    assert entry.options["sort_by_due"] is False
    assert (await send(6, {"sort_by_due": True}))["success"]

    # Handy entfernen
    assert (await send(7, {"notify": {"person.alex": ""}}))["success"]
    assert entry.options[CONF_NOTIFY] == {}
    assert mgr.settings_view()["show_fuel"] is True
    assert (await send(100, {"show_fuel": False}))["success"]
    assert mgr.snapshot()["settings"]["show_fuel"] is False
    assert (await send(101, {"show_fuel": "nein"}))["success"] is False
    assert (await send(102, {"show_fuel": True}))["success"]

    # Aussehen der Karte: Standard "classic", nur bekannte Werte
    assert mgr.settings_view()["card_design"] == "classic"
    assert (await send(103, {"card_design": "modern"}))["success"]
    assert entry.options["card_design"] == "modern" and mgr.snapshot()["settings"]["card_design"] == "modern"
    assert (await send(104, {"card_design": "bunt"}))["success"] is False
    assert entry.options["card_design"] == "modern"


async def test_settings_change_applies_without_reload(hass, freezer):
    freezer.move_to(FROZEN)
    notify = async_mock_service(hass, "notify", "mobile_app_alex")
    await setup_entry(hass, {"lead_days": 5})
    vid = await add_vehicle(hass, odometer=1, tuv={"due_date": "2026-12-31"})
    await hass.data[DOMAIN].async_maintenance()
    assert len(notify) == 0  # 21 Tage sind noch nicht "bald" (5 Tage Vorlauf)
    assert hass.data[DOMAIN].save_settings({"lead_days": 30}) is None
    await hass.async_block_till_done()
    assert hass.data[DOMAIN].vehicles[vid]["tuv"]["due_date"] == "2026-12-31"
    assert len(notify) == 1  # jetzt "bald": die Erinnerung kommt sofort


async def test_card_file_is_served_and_registered(hass, hass_client_no_auth):
    from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL

    await setup_entry(hass)
    urls = hass.data[DATA_EXTRA_MODULE_URL].urls
    assert "/api/garage/card.js" in urls, urls  # eingetragen ist nur der Lader mit fester Adresse
    client = await hass_client_no_auth()
    response = await client.get("/api/garage/card.js")
    assert response.status == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert "/garage_static/garage-card.js?v=" in await response.text()
    response = await client.get("/garage_static/garage-card.js")
    assert response.status == 200
    assert "garage-card" in await response.text()
    response = await client.get("/garage_static/translations/de.json")
    assert response.status == 200


async def test_websocket_version(hass, hass_ws_client):
    from custom_components.garage.const import FRONTEND_VERSION

    await preload_frontend(hass)
    client = await hass_ws_client(hass)
    await setup_entry(hass)
    await client.send_json({"id": 1, "type": "garage/version"})
    msg = await client.receive_json()
    assert msg["success"] and msg["result"] == {"version": FRONTEND_VERSION}


def test_card_fallback_version_matches_integration():
    """Sonst zeigt die Karte dauernd "Bitte neu laden", wenn die Adresse einmal keine Version trägt."""
    import re
    from pathlib import Path

    from custom_components.garage.const import FRONTEND_VERSION

    js = (Path(__file__).parent.parent / "custom_components" / "garage" / "frontend" / "garage-card.js").read_text()
    assert re.search(r'catch \(e\) \{ return "([\d.]+)"; \}', js).group(1) == FRONTEND_VERSION


async def test_tuv_is_tied_to_the_month(hass, hass_ws_client, freezer):
    await preload_frontend(hass)
    client = await hass_ws_client(hass)  # vor dem Zeitsprung anmelden
    freezer.move_to(FROZEN)
    await setup_entry(hass)
    for given, expected in (("2027-03", "2027-03-31"), ("2028-02-10", "2028-02-29"), ("2027-13", None), ("", None)):
        vid = await add_vehicle(hass, name=f"V{given}", tuv={"due_date": given})
        assert hass.data[DOMAIN].vehicles[vid]["tuv"]["due_date"] == expected, given

    vid = await add_vehicle(hass, name="Golf", tuv={"due_date": "2026-12", "interval_months": 24})
    mgr = hass.data[DOMAIN]
    await client.send_json({"id": 1, "type": "garage/complete", "vehicle_id": vid, "item_id": "tuv", "date": "2026-12-10", "next_date": "2029-03"})
    while True:
        message = await client.receive_json()
        if message["type"] == "result":
            break
    assert message["success"] and mgr.vehicles[vid]["tuv"]["due_date"] == "2029-03-31"

    # Ohne Vorgabe: Erledigt-Datum + Intervall, auf das Monatsende
    await hass.services.async_call(DOMAIN, "complete_item", {"vehicle": "Golf", "item": "TÜV", "date": "2026-12-10"}, blocking=True)
    assert mgr.vehicles[vid]["tuv"]["due_date"] == "2028-12-31"
    await hass.services.async_call(DOMAIN, "complete_item", {"vehicle": "Golf", "item": "TÜV", "date": "2026-02-03", "next_date": "2028-02-10"}, blocking=True)
    assert mgr.vehicles[vid]["tuv"]["due_date"] == "2028-02-29"


async def test_tuv_texts_show_the_month(hass, freezer):
    from custom_components.garage.i18n import when_text

    freezer.move_to(FROZEN)
    await setup_entry(hass)
    vid = await add_vehicle(hass, tuv={"due_date": "2027-01"})
    item = next(i for i in hass.data[DOMAIN].vehicle_items(hass.data[DOMAIN].vehicles[vid]) if i["id"] == "tuv")
    assert when_text("de", item) == "Fällig im Januar 2027 (in 52 Tagen)"
    assert when_text("en", item) == "Due in January 2027 (in 52 days)"
    item["days_left"] = 0
    assert when_text("de", item) == "Fällig im Januar 2027: heute ist der letzte Tag"


async def test_insurance_year_asks_for_start_km(hass, freezer):
    freezer.move_to(FROZEN)
    notify = async_mock_service(hass, "notify", "mobile_app_alex")
    events = async_capture_events(hass, EVENT_REMINDER)
    await setup_entry(hass)
    vid = await add_vehicle(
        hass, odometer=20000, tuv={"enabled": False}, service={"enabled": False},
        insurance={"enabled": True, "limit_km": 15000, "start_date": "2025-12-01", "start_km": 5000, "track_change": False},
    )
    mgr = hass.data[DOMAIN]
    await mgr.async_maintenance()
    ins = mgr.vehicles[vid]["insurance"]
    assert ins["start_date"] == "2026-12-01" and ins["start_pending"] is True

    items = {i["id"]: i for i in mgr.vehicle_items(mgr.vehicles[vid])}
    assert items["ins_start"]["status"] == "soon" and items["ins_start"]["start_date"] == "2026-12-01"
    assert mgr.snapshot()["vehicles"][0]["attention"] >= 1
    assert [e.data["item"] for e in events if e.data["item"] == "ins_start"] == ["ins_start"]
    texts = [c.data["message"] for c in notify if "ins_start" in c.data["data"]["tag"]]
    assert len(texts) == 1 and ("Kilometerstand" in texts[0] or "odometer" in texts[0])
    await mgr.async_maintenance()  # nicht doppelt
    assert len([c for c in notify if "ins_start" in c.data["data"]["tag"]]) == 1

    # Eintragen: rechnet die Laufleistung neu und räumt die Aufgabe ab
    await hass.services.async_call(DOMAIN, "set_insurance_start", {"vehicle": "Passat", "km": 19500}, blocking=True)
    ins = mgr.vehicles[vid]["insurance"]
    assert ins["start_km"] == 19500 and ins["start_pending"] is False
    items = {i["id"]: i for i in mgr.vehicle_items(mgr.vehicles[vid])}
    assert "ins_start" not in items and items["ins_km"]["used"] == 500
    assert mgr.history[-1]["item"] == "ins_start" and mgr.history[-1]["km"] == 19500


async def test_insurance_start_manual_edit_clears_pending_and_websocket(hass, hass_ws_client, freezer):
    await preload_frontend(hass)
    client = await hass_ws_client(hass)  # vor dem Zeitsprung anmelden
    freezer.move_to(FROZEN)
    await setup_entry(hass)
    vid = await add_vehicle(
        hass, odometer=20000, tuv={"enabled": False}, service={"enabled": False},
        insurance={"enabled": True, "limit_km": 15000, "start_date": "2025-12-01", "start_km": 5000, "track_change": False},
    )
    mgr = hass.data[DOMAIN]
    await mgr.async_maintenance()
    assert mgr.vehicles[vid]["insurance"]["start_pending"] is True
    # Karte speichert das Fahrzeug unverändert -> bleibt offen
    config = mgr.snapshot()["vehicles"][0]["config"]
    mgr.save_vehicle({"insurance": config["insurance"]}, vid)
    assert mgr.vehicles[vid]["insurance"]["start_pending"] is True
    # Von Hand geänderter Start-Kilometer gilt als bestätigt
    mgr.save_vehicle({"insurance": {**config["insurance"], "start_km": 19800}}, vid)
    assert mgr.vehicles[vid]["insurance"]["start_pending"] is False

    await client.send_json({"id": 1, "type": "garage/set_insurance_start", "vehicle_id": vid, "km": 19900})
    while True:
        message = await client.receive_json()
        if message["type"] == "result":
            break
    assert message["success"] and mgr.vehicles[vid]["insurance"]["start_km"] == 19900
    await client.send_json({"id": 2, "type": "garage/set_insurance_start", "vehicle_id": "nope", "km": 1})
    while True:
        message = await client.receive_json()
        if message["type"] == "result":
            break
    assert message["success"] is False


async def test_tire_dates_from_settings_reach_the_card(hass, freezer):
    from homeassistant.helpers.dispatcher import async_dispatcher_connect

    from custom_components.garage.const import SIGNAL_UPDATED

    freezer.move_to(FROZEN)
    entry = await setup_entry(hass)
    vid = await add_vehicle(hass, tires={"enabled": True, "current": "summer"}, tuv={"enabled": False}, service={"enabled": False})
    mgr = hass.data[DOMAIN]

    def tire_due():
        return next(i for i in mgr.vehicle_items(mgr.vehicles[vid]) if i["id"] == "tires")["due_date"]

    assert tire_due() < "2026-12-11"  # Winterreifen wären seit 15.10. fällig
    signals = []
    unsub = async_dispatcher_connect(hass, SIGNAL_UPDATED, lambda: signals.append(1))
    assert mgr.save_settings({"winter_from": "12-20"}) is None
    await hass.async_block_till_done()
    unsub()
    assert entry.options["winter_from"] == "12-20"
    assert hass.data[DOMAIN] is mgr  # kein Neuladen
    assert signals, "die Karte muss die neuen Daten bekommen"
    assert mgr.snapshot()["settings"]["winter_from"] == "12-20"
    assert tire_due() == "2026-12-20"  # Sommerreifen sind jetzt bis 20.12. richtig


async def test_there_is_no_separate_options_dialog(hass):
    entry = await setup_entry(hass)
    assert entry.supports_options is False  # alle Einstellungen liegen im Zahnrad der Karte
async def test_tire_inventory_items_and_reminders(hass, freezer):
    freezer.move_to(FROZEN)
    notify = async_mock_service(hass, "notify", "mobile_app_alex")
    events = async_capture_events(hass, EVENT_REMINDER)
    await setup_entry(hass)
    vid = await add_vehicle(
        hass, odometer=1, tuv={"enabled": False}, service={"enabled": False},
        tires={"enabled": True, "current": "winter"},
        tire_sets=[
            {"id": "w1", "name": "Winter Conti", "season": "winter", "size": "205/55 R16", "made": "2021-06"},
            {"id": "s1", "name": "Sommer Michelin", "season": "summer", "made": "2022-03", "max_age": 8},
            {"id": "s0", "name": "Alte Sommerreifen", "season": "summer", "made": "2010-01", "active": False},
            {"id": "x1", "name": "Neu ohne Datum", "season": "allseason"},
            {"season": "kaputt"},  # nichts eingetragen -> wird verworfen
        ],
    )
    mgr = hass.data[DOMAIN]
    assert [t["id"] for t in mgr.vehicles[vid]["tire_sets"]] == ["w1", "s1", "s0", "x1"]
    assert mgr.vehicles[vid]["tire_sets"][0]["made"] == "2021-06-30"

    items = {i["id"]: i for i in mgr.vehicle_items(mgr.vehicles[vid])}
    assert "tireage_s0" not in items  # ausgemustert
    winter, summer, new = items["tireage_w1"], items["tireage_s1"], items["tireage_x1"]
    assert winter["status"] == "ok" and winter["mounted"] is True and winter["max_age"] == 6
    assert winter["due_date"] == "2027-06-30" and winter["age_months"] == 66
    assert summer["max_age"] == 8 and summer["due_date"] == "2030-03-31" and summer["mounted"] is False
    assert new["status"] == "unset"

    # Drei Monate später: der Winter-Satz ist fast zu alt, danach zu alt
    freezer.move_to("2027-04-20 20:00:00+00:00")
    await mgr.async_maintenance()
    soon = [c for c in notify if "tireage_w1" in c.data["data"]["tag"]]
    assert len(soon) == 1 and "Winter Conti" in soon[0].data["title"] and ("Juni 2021" in soon[0].data["message"] or "June 2021" in soon[0].data["message"])
    freezer.move_to("2027-07-05 20:00:00+00:00")
    await mgr.async_maintenance()
    assert [e.data["kind"] for e in events if e.data["item"] == "tireage_w1"] == ["soon", "overdue"]
    assert mgr.snapshot()["vehicles"][0]["worst"] == "overdue"


async def test_tire_inventory_complete_new_tires(hass, hass_ws_client, freezer):
    await preload_frontend(hass)
    client = await hass_ws_client(hass)
    freezer.move_to(FROZEN)
    await setup_entry(hass)
    vid = await add_vehicle(
        hass, tuv={"enabled": False}, service={"enabled": False},
        tire_sets=[{"id": "w1", "name": "Winter Conti", "season": "winter", "made": "2015-11"}],
    )
    mgr = hass.data[DOMAIN]
    assert next(i for i in mgr.vehicle_items(mgr.vehicles[vid]) if i["id"] == "tireage_w1")["status"] == "overdue"

    # ohne Herstelldatum geht es nicht
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "complete_item", {"vehicle": "Passat", "item": "Winter Conti"}, blocking=True)
    assert not await mgr.async_complete(vid, "tireage_w1")

    await client.send_json({"id": 1, "type": "garage/complete", "vehicle_id": vid, "item_id": "tireage_w1", "next_date": "2026-10"})
    while True:
        message = await client.receive_json()
        if message["type"] == "result":
            break
    assert message["success"]
    mgr = hass.data[DOMAIN]
    assert mgr.vehicles[vid]["tire_sets"][0]["made"] == "2026-10-31"
    item = next(i for i in mgr.vehicle_items(mgr.vehicles[vid]) if i["id"] == "tireage_w1")
    assert item["status"] == "ok" and item["age_months"] == 2
    assert mgr.history[-1]["item"] == "tireage_w1"

    await hass.services.async_call(
        DOMAIN, "complete_item", {"vehicle": "Passat", "item": "winter conti", "next_date": "2026-11-20"}, blocking=True
    )
    assert hass.data[DOMAIN].vehicles[vid]["tire_sets"][0]["made"] == "2026-11-30"


async def test_tire_max_age_setting(hass, hass_ws_client, freezer):
    await preload_frontend(hass)
    client = await hass_ws_client(hass)
    freezer.move_to(FROZEN)
    entry = await setup_entry(hass)
    vid = await add_vehicle(hass, tuv={"enabled": False}, service={"enabled": False},
                            tire_sets=[{"id": "w1", "name": "Winter", "season": "winter", "made": "2021-06"}])
    mgr = hass.data[DOMAIN]
    assert mgr.settings_view()["tire_max_age_years"] == 6
    await client.send_json({"id": 1, "type": "garage/save_settings", "settings": {"tire_max_age_years": 8}})
    while True:
        message = await client.receive_json()
        if message["type"] == "result":
            break
    assert message["success"]
    await hass.async_block_till_done()
    item = next(i for i in mgr.vehicle_items(mgr.vehicles[vid]) if i["id"] == "tireage_w1")
    assert item["max_age"] == 8 and item["due_date"] == "2029-06-30"
    assert mgr.save_settings({"tire_max_age_years": 0}) == "invalid_tire_max_age_years"

    assert entry.options["tire_max_age_years"] == 8


async def test_history_costs_split_fuel_and_maintenance(hass, hass_ws_client):
    await setup_entry(hass)
    client = await hass_ws_client(hass)
    vid = await add_vehicle(hass, odometer=1000, fuel={"enabled": True})
    other = await add_vehicle(hass, odometer=1000)
    mgr = hass.data[DOMAIN]
    await client.send_json({"id": 1, "type": "garage/add_history", "vehicle_id": vid, "name": "Bremsen", "date": iso(0), "cost": 100})
    assert (await recv_result(client, 1))["success"]
    await client.send_json({"id": 2, "type": "garage/save_fuel", "vehicle_id": vid, "date": iso(0), "km": 1500, "liters": 40, "price": 70})
    assert (await recv_result(client, 2))["success"]
    await client.send_json({"id": 3, "type": "garage/save_fuel", "vehicle_id": vid, "date": iso(0), "km": 1800, "liters": 20})  # ohne Preis
    assert (await recv_result(client, 3))["success"]

    view = mgr.history_view(vid)
    assert view["costs"]["total"] == 100  # Wartung allein, wie bisher
    assert view["fuel_costs"]["total"] == 70 and view["fuel_costs"]["count"] == 2 and view["fuel_costs"]["with_cost"] == 1
    assert view["all_costs"]["total"] == 170 and view["all_costs"]["year"] == 170
    assert mgr.costs_this_year(vid) == 170  # Sensor und Fahrzeugzeile mit Tanken
    assert mgr.vehicle_view(mgr.vehicles[vid])["costs"]["year"] == 170
    assert mgr.costs_this_year(other) == 0
    # Ohne Tankbuch keine Tankzeilen
    view = mgr.history_view(other)
    assert view["fuel_costs"] is None and view["all_costs"] is None


async def test_fuel_log_service_websocket_and_sensors(hass, hass_ws_client):
    entry = await setup_entry(hass)
    vid = await add_vehicle(hass, odometer=1000, fuel={"enabled": True})
    mgr = hass.data[DOMAIN]
    assert entity_id(hass, entry, vid, "fuel_consumption") is not None
    assert entity_id(hass, entry, vid, "fuel_cost") is not None

    await hass.services.async_call(DOMAIN, "add_fuel", {"vehicle": "Passat", "km": 1500, "liters": 40, "price": 70}, blocking=True)
    assert mgr.vehicles[vid]["odometer"] == 1500  # höherer Stand wird übernommen
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "garage/save_fuel", "vehicle_id": vid, "date": iso(0), "km": 2000, "liters": 30, "price": 54})
    result = await client.receive_json()
    assert result["success"]
    await hass.async_block_till_done()
    assert mgr.vehicles[vid]["odometer"] == 2000

    state = hass.states.get(entity_id(hass, entry, vid, "fuel_consumption"))
    assert float(state.state) == 6.0  # 30 l auf 500 km
    assert float(hass.states.get(entity_id(hass, entry, vid, "fuel_cost")).state) == 10.8  # 54 / 500 km

    # Nachtrag mit kleinerem Kilometerstand lässt den aktuellen Stand unberührt
    await hass.services.async_call(DOMAIN, "add_fuel", {"vehicle": "Passat", "km": 1200, "liters": 5, "full": False}, blocking=True)
    assert mgr.vehicles[vid]["odometer"] == 2000
    entry_id = result["result"]["id"]
    await client.send_json({"id": 2, "type": "garage/delete_fuel", "vehicle_id": vid, "entry_id": entry_id})
    assert (await client.receive_json())["success"]
    assert len(mgr.vehicles[vid]["fuel_log"]) == 2

    # Tankbuch überlebt das Bearbeiten des Fahrzeugs
    mgr.save_vehicle({"name": "Passat", "est_year_km": 12000}, vid)
    assert len(mgr.vehicles[vid]["fuel_log"]) == 2
    assert mgr.snapshot()["vehicles"][0]["fuel"]["count"] == 2


async def test_fuel_log_rejects_bad_input_and_stays_off_by_default(hass, hass_ws_client):
    entry = await setup_entry(hass)
    vid = await add_vehicle(hass)
    assert entity_id(hass, entry, vid, "fuel_consumption") is None
    with pytest.raises(Exception):
        await hass.services.async_call(DOMAIN, "add_fuel", {"vehicle": "Passat", "km": 10, "liters": 0}, blocking=True)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "add_fuel", {"vehicle": "Nope", "km": 10, "liters": 5}, blocking=True)
async def recv_result(client, msg_id):
    while True:  # zwischendurch kommen Ereignisse eines Abos
        message = await client.receive_json()
        if message["type"] == "result" and message["id"] == msg_id:
            return message


async def test_history_and_costs_via_websocket(hass, hass_ws_client):
    entry = await setup_entry(hass)
    client = await hass_ws_client(hass)
    vid = await add_vehicle(
        hass, odometer=100000,
        service={"enabled": True, "due_date": iso(-1), "interval_months": 12, "interval_km": 15000},
    )
    await client.send_json({"id": 1, "type": "garage/complete", "vehicle_id": vid, "item_id": "service",
                            "date": iso(0), "km": 100100, "cost": 249.9, "note": "Inspektion"})
    assert (await recv_result(client, 1))["success"]
    await client.send_json({"id": 2, "type": "garage/add_history", "vehicle_id": vid, "name": "Bremsen",
                            "date": iso(-5), "km": 99900, "cost": "120.50"})
    result = await recv_result(client, 2)
    assert result["success"]
    manual_id = result["result"]["id"]
    await client.send_json({"id": 3, "type": "garage/add_history", "vehicle_id": vid, "name": " ", "date": iso(0)})
    assert (await recv_result(client, 3))["success"] is False  # Name fehlt
    await client.send_json({"id": 4, "type": "garage/add_history", "vehicle_id": "nope", "name": "X", "date": iso(0)})
    assert (await recv_result(client, 4))["success"] is False

    await client.send_json({"id": 5, "type": "garage/history", "vehicle_id": vid})
    view = (await recv_result(client, 5))["result"]
    assert [e["name"] for e in view["entries"]] == ["service", "Bremsen"]  # neueste zuerst
    service_entry = view["entries"][0]
    assert service_entry["cost"] == 249.9 and service_entry["note"] == "Inspektion" and service_entry["km"] == 100100
    assert view["costs"]["total"] == 370.4 and view["currency"] == hass.config.currency

    # Nachträglich korrigieren: Kosten ändern, Kosten leeren, Eintrag löschen
    await client.send_json({"id": 6, "type": "garage/update_history", "entry_id": service_entry["id"], "cost": 259.9, "note": ""})
    assert (await recv_result(client, 6))["success"]
    await client.send_json({"id": 7, "type": "garage/update_history", "entry_id": "nope", "cost": 1})
    assert (await recv_result(client, 7))["success"] is False
    mgr = hass.data[DOMAIN]
    entry_now = next(h for h in mgr.history if h["id"] == service_entry["id"])
    assert entry_now["cost"] == 259.9 and entry_now["note"] == "" and entry_now["name"] == "service"
    await hass.async_block_till_done()
    costs = hass.states.get(entity_id(hass, entry, vid, "costs_year"))
    assert costs.attributes["unit_of_measurement"] == hass.config.currency
    assert costs.attributes["total"] == 380.4

    await client.send_json({"id": 8, "type": "garage/delete_history", "entry_id": manual_id})
    assert (await recv_result(client, 8))["success"]
    await client.send_json({"id": 9, "type": "garage/delete_history", "entry_id": manual_id})
    assert (await recv_result(client, 9))["success"] is False
    await client.send_json({"id": 10, "type": "garage/subscribe"})
    assert (await recv_result(client, 10))["success"]
    event = await client.receive_json()
    assert event["event"]["vehicles"][0]["costs"]["total"] == 259.9


async def test_complete_service_call_with_cost(hass):
    await setup_entry(hass)
    vid = await add_vehicle(hass, odometer=1000, tuv={"due_date": iso(10)})
    await hass.services.async_call(DOMAIN, "complete_item", {"vehicle": "Passat", "item": "TÜV", "cost": 139}, blocking=True)
    mgr = hass.data[DOMAIN]
    assert mgr.history[-1]["cost"] == 139.0 and mgr.history[-1]["item"] == "tuv"
    assert mgr.vehicle_view(mgr.vehicles[vid])["costs"]["year"] == 139.0
    with pytest.raises(Exception):
        await hass.services.async_call(DOMAIN, "complete_item", {"vehicle": "Passat", "item": "TÜV", "cost": -5}, blocking=True)


async def test_history_is_kept_per_vehicle_and_removed_with_vehicle(hass):
    from custom_components.garage.manager import HISTORY_PER_VEHICLE

    await setup_entry(hass)
    mgr = hass.data[DOMAIN]
    first = await add_vehicle(hass)
    second = mgr.save_vehicle({"name": "Golf"})
    await hass.async_block_till_done()
    mgr.add_history(second, {"name": "Wäsche", "date": iso(-400), "cost": 10})
    for i in range(HISTORY_PER_VEHICLE + 5):
        mgr.add_history(first, {"name": f"Fahrt {i}", "date": iso(-i)})
    assert len(mgr.vehicle_history(first)) == HISTORY_PER_VEHICLE
    assert len(mgr.vehicle_history(second)) == 1  # das andere Fahrzeug verliert nichts
    assert mgr.vehicle_history(first)[-1]["name"] == f"Fahrt {HISTORY_PER_VEHICLE - 1}"  # die ältesten fallen weg
    assert mgr.delete_vehicle(second)
    assert not mgr.vehicle_history(second)


async def test_old_history_entries_get_ids(hass, hass_storage):
    hass_storage[DOMAIN] = {
        "version": 1, "key": DOMAIN,
        "data": {
            "vehicles": [{"id": "v1", "name": "Passat"}],
            "history": [
                {"at": "2026-01-02T10:00:00+01:00", "vehicle": "v1", "item": "tuv", "name": "tuv", "km": 5000, "date": "2026-01-02", "note": ""},
                {"at": "2026-01-03T10:00:00+01:00", "vehicle": "gone", "item": "tuv", "name": "tuv", "km": 1, "date": "2026-01-03", "note": ""},
            ],
        },
    }
    await setup_entry(hass)
    mgr = hass.data[DOMAIN]
    assert len(mgr.history) == 1  # Historie eines gelöschten Fahrzeugs fällt weg
    old = mgr.history[0]
    assert old["id"] and old["cost"] is None and old["km"] == 5000
    assert mgr.update_history(old["id"], {"cost": "89,00"})
    assert mgr.history[0]["cost"] == 89.0


async def test_parse_receipt_via_websocket(hass, hass_ws_client):
    import base64
    import io

    from pypdf import PdfWriter

    await setup_entry(hass)
    out = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(out)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "garage/parse_receipt", "filename": "Beleg_16_12_2026_06.21.36.pdf",
                            "data": base64.b64encode(out.getvalue()).decode()})
    result = await client.receive_json()
    assert result["success"] and result["result"]["date"] == "2026-12-16"
    assert result["result"]["image_only"] is True
    await client.send_json({"id": 2, "type": "garage/parse_receipt", "filename": "x.pdf", "data": base64.b64encode(b"kein pdf").decode()})
    assert (await client.receive_json())["success"] is False
    await client.send_json({"id": 3, "type": "garage/parse_receipt", "filename": "x.pdf", "data": "%%%"})
    assert (await client.receive_json())["success"] is False


class FakeAITask:
    """Stellt eine AI-Task-Entität nach, die den Beleg liest."""

    def __init__(self, data, features=3):
        self.supported_features = features  # 1 = Daten erzeugen, 2 = Anhänge
        self.data = data
        self.seen = []

    async def internal_async_generate_data(self, session, task):
        from types import SimpleNamespace

        self.seen = [(a.mime_type, a.path.exists(), a.path) for a in task.attachments]
        return SimpleNamespace(data=self.data)


def _stub_ai_task_modules(monkeypatch):
    """ai_task und conversation ziehen in der Testumgebung viele Pakete nach (turbojpeg, hassil, ...).
    Die Bausteine, die Garage braucht, werden hier nachgestellt, getestet wird Garages Ablauf."""
    import sys
    from dataclasses import dataclass
    from pathlib import Path
    from types import ModuleType

    @dataclass
    class Attachment:
        media_content_id: str
        mime_type: str
        path: Path

    @dataclass
    class GenDataTask:
        name: str
        instructions: str
        structure: object
        attachments: list

    def module(name, **attrs):
        mod = ModuleType(name)
        mod.__dict__.update(attrs)
        monkeypatch.setitem(sys.modules, name, mod)

    class Feature(int):
        GENERATE_DATA = 1
        SUPPORT_ATTACHMENTS = 2

    module("homeassistant.components.conversation", Attachment=Attachment)
    module("homeassistant.components.ai_task.const", AITaskEntityFeature=Feature)
    module("homeassistant.components.ai_task.task", GenDataTask=GenDataTask)


async def _parse(hass, client, msg_id, data, filename):
    import base64

    await client.send_json({"id": msg_id, "type": "garage/parse_receipt", "filename": filename,
                            "data": base64.b64encode(data).decode()})
    return await client.receive_json()


async def test_receipt_photo_goes_to_the_ai_only_when_switched_on(hass, hass_ws_client, monkeypatch):
    from custom_components.garage import receipt as R

    entry = await setup_entry(hass)
    client = await hass_ws_client(hass)
    jpeg = b"\xff\xd8\xff\xe0" + b"0" * 100
    _stub_ai_task_modules(monkeypatch)
    fake = FakeAITask({"date": "2026-12-16", "liters": 28.05, "price": 57.75})
    monkeypatch.setattr(R, "_get_ai_entity", lambda hass_, entity_id: fake if entity_id == "ai_task.test" else None)

    # aus (Standard): nichts geht an die KI, nur das Datum aus dem Dateinamen
    result = (await _parse(hass, client, 1, jpeg, "IMG_20261216_065501.jpg"))["result"]
    assert result == {"date": "2026-12-16", "source": "none+name", "image_only": True}
    assert fake.seen == []

    # an: die KI liest Liter und Preis, die Temp-Dateien werden gelöscht
    assert (await _settings(hass, client, 2, {"receipt_ai": "ai_task.test"}))["success"]
    assert hass.data[DOMAIN].settings_view()["receipt_ai"] == "ai_task.test"
    result = (await _parse(hass, client, 3, jpeg, "IMG_20261216_065501.jpg"))["result"]
    assert result["source"] == "ai" and result["liters"] == 28.05 and result["price"] == 57.75
    assert fake.seen[0][0] == "image/jpeg" and fake.seen[0][1] is True and not fake.seen[0][2].exists()

    # unsinnige Antworten der KI werden verworfen
    fake.data = {"date": "gestern", "liters": 9000, "price": -3}
    result = (await _parse(hass, client, 4, jpeg, "foto.jpg"))["result"]
    assert result.get("ai_failed") is True and "liters" not in result

    # Entität ohne Anhänge oder unbekannt: kein Absturz
    fake.supported_features = 1
    assert (await _parse(hass, client, 5, jpeg, "foto.jpg"))["result"].get("ai_failed") is True
    assert (await _settings(hass, client, 6, {"receipt_ai": "light.kitchen"}))["success"] is False
    assert (await _settings(hass, client, 7, {"receipt_ai": ""}))["success"]


async def _settings(hass, client, msg_id, settings):
    await client.send_json({"id": msg_id, "type": "garage/save_settings", "settings": settings})
    return await client.receive_json()


async def test_receipt_inbox_imports_and_sorts_files(hass, monkeypatch, tmp_path):
    from pathlib import Path

    from custom_components.garage import inbox

    monkeypatch.setattr(inbox, "INBOX", str(tmp_path / "receipts"))  # frischer Ordner, nicht das Testverzeichnis von HA
    await setup_entry(hass)
    vid = await add_vehicle(hass, odometer=50000, fuel={"enabled": True})
    other = await add_vehicle(hass, name="Golf")  # ohne Tankbuch: bekommt keinen Ordner
    base = Path(hass.config.path(inbox.INBOX))
    reads = {"a.pdf": {"date": "2026-12-16", "liters": 40.0, "price": 72.5, "images": []},
             "b.pdf": {"date": "2026-12-16", "liters": 40.0, "price": 72.5, "images": []},  # dasselbe noch einmal
             "c.pdf": {"liters": 30.0, "images": []}}  # Preis fehlt
    monkeypatch.setattr(inbox, "read_receipt", lambda raw, name: dict(reads[name]))
    await inbox.async_scan(hass, hass.data[DOMAIN])  # legt nur die Ordner an
    folder = base / "Passat"
    assert folder.is_dir() and not (base / "Golf").exists() and other
    events = async_capture_events(hass, inbox.EVENT)
    for name in reads:
        (folder / name).write_bytes(b"%PDF-1.4 x")
    assert await inbox.async_scan(hass, hass.data[DOMAIN]) == 3
    await hass.async_block_till_done()

    log = hass.data[DOMAIN].vehicles[vid]["fuel_log"]
    assert len(log) == 1 and log[0]["km"] == 50000 and log[0]["liters"] == 40.0 and "estimated" in log[0]["note"]
    assert sorted(p.name for p in (folder / "erledigt").iterdir()) == ["a.pdf", "b.pdf"]
    assert [p.name for p in (folder / "fehler").iterdir()] == ["c.pdf"]
    assert sorted(e.data["result"] for e in events) == ["duplicate", "failed", "imported"]


async def test_import_receipt_service_checks_path(hass):
    await setup_entry(hass)
    await add_vehicle(hass, odometer=1000, fuel={"enabled": True})
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "import_receipt", {"vehicle": "Passat", "file": "/etc/passwd"}, blocking=True)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "import_receipt", {"vehicle": "Passat", "file": hass.config.path("fehlt.pdf")}, blocking=True
        )


async def test_import_receipt_service_with_base64_data(hass, monkeypatch):
    import base64

    from custom_components.garage import inbox

    await setup_entry(hass)
    vid = await add_vehicle(hass, odometer=1000, fuel={"enabled": True})
    monkeypatch.setattr(inbox, "read_receipt", lambda raw, name: {"date": "2026-12-16", "liters": 40.0, "price": 72.5, "images": []})
    data = base64.b64encode(b"%PDF-1.4 x").decode()
    await hass.services.async_call(DOMAIN, "import_receipt", {"vehicle": "Passat", "data": data, "filename": "pace.pdf"}, blocking=True)
    log = hass.data[DOMAIN].vehicles[vid]["fuel_log"]
    assert len(log) == 1 and log[0]["price"] == 72.5 and log[0]["km"] == 1000
    for bad in ({"data": data, "file": "/x"}, {}, {"data": "%%%"}):  # beides, nichts, kein Base64
        with pytest.raises(ServiceValidationError):
            await hass.services.async_call(DOMAIN, "import_receipt", {"vehicle": "Passat", **bad}, blocking=True)
    await hass.services.async_call(DOMAIN, "import_receipt", {"vehicle": "Passat", "data": data}, blocking=True)
    assert len(hass.data[DOMAIN].vehicles[vid]["fuel_log"]) == 1


async def test_allseason_as_summer_and_year_round(hass):
    await setup_entry(hass)
    sets = [
        {"id": "w1", "name": "Winter", "season": "winter", "made": "2021-06"},
        {"id": "a1", "name": "Allwetter", "season": "allseason", "made": "2022-03"},
    ]
    vid = await add_vehicle(hass, odometer=1, tuv={"enabled": False}, service={"enabled": False},
                            tires={"enabled": True, "current": "summer", "summer_type": "allseason"}, tire_sets=sets)
    mgr = hass.data[DOMAIN]
    items = {i["id"]: i for i in mgr.vehicle_items(mgr.vehicles[vid])}
    assert items["tireage_a1"]["mounted"] is True and items["tireage_w1"]["mounted"] is False
    assert items["tires"]["summer_type"] == "allseason"  # Wechsel-Erinnerung bleibt
    await hass.services.async_call(DOMAIN, "complete_item", {"vehicle": "Passat", "item": "Reifen"}, blocking=True)
    items = {i["id"]: i for i in mgr.vehicle_items(mgr.vehicles[vid])}
    assert items["tireage_w1"]["mounted"] is True and items["tireage_a1"]["mounted"] is False

    vid2 = await add_vehicle(hass, name="Golf", odometer=1, tuv={"enabled": False}, service={"enabled": False},
                             tires={"enabled": True, "current": "winter", "year_round": True}, tire_sets=sets)
    items = {i["id"]: i for i in mgr.vehicle_items(mgr.vehicles[vid2])}
    assert "tires" not in items  # ganzjährig: keine Wechsel-Erinnerung
    assert items["tireage_a1"]["mounted"] is True and items["tireage_w1"]["mounted"] is False


async def test_old_tires_data_keeps_working(hass):
    await setup_entry(hass)
    vid = await add_vehicle(hass, odometer=1, tires={"enabled": True, "current": "summer"})
    tires = hass.data[DOMAIN].vehicles[vid]["tires"]
    assert tires["summer_type"] == "summer" and tires["year_round"] is False


async def test_fuel_tank_size_range_warning_and_missed_stop(hass, hass_ws_client):
    entry = await setup_entry(hass)
    vid = await add_vehicle(hass, odometer=1000, fuel={"enabled": True, "tank_liters": "50"})
    mgr = hass.data[DOMAIN]
    assert mgr.vehicles[vid]["fuel"]["tank_liters"] == 50
    client = await hass_ws_client(hass)

    async def save(msg_id, **fields):
        await client.send_json({"id": msg_id, "type": "garage/save_fuel", "vehicle_id": vid, "date": iso(0), **fields})
        return await client.receive_json()

    assert (await save(1, km=1000, liters=40))["success"]
    second = await save(2, km=1500, liters=30)
    assert second["result"]["warnings"] == []
    over = await save(3, km=2000, liters=60)  # mehr als in den Tank passt
    assert "over_tank" in over["result"]["warnings"]
    await hass.async_block_till_done()

    view = mgr.snapshot()["vehicles"][0]["fuel"]
    assert view["tank_liters"] == 50 and view["range_km"] is not None
    state = hass.states.get(entity_id(hass, entry, vid, "fuel_consumption"))
    assert state.attributes["tank_liters"] == 50 and state.attributes["estimated_range_km"] == view["range_km"]

    # "Tankstopp davor vergessen" nimmt diesen Abstand aus der Rechnung
    gap = await save(4, km=4000, liters=40, missed=True)
    assert gap["result"]["missed"] is True
    stats = mgr.snapshot()["vehicles"][0]["fuel"]
    assert stats["km_tracked"] == 1000  # 1000 -> 2000 zählt, 2000 -> 4000 nicht

    # Das Tankvolumen bleibt beim Bearbeiten erhalten und lässt sich leeren
    mgr.save_vehicle({"name": "Passat", "est_year_km": 12000}, vid)
    assert mgr.vehicles[vid]["fuel"]["tank_liters"] == 50
    mgr.save_vehicle({"name": "Passat", "fuel": {"enabled": True, "tank_liters": ""}}, vid)
    assert mgr.vehicles[vid]["fuel"]["tank_liters"] is None
