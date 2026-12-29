"""Texte der Benachrichtigungen (Deutsch / Englisch)."""
from __future__ import annotations

from datetime import date
from typing import Any

from homeassistant.core import HomeAssistant

ITEM_NAMES = {
    "de": {"tuv": "TÜV", "service": "Service", "tires": "Reifenwechsel", "ins_change": "Versicherungswechsel", "ins_km": "Jahreslaufleistung", "ins_start": "Startkilometer", "tire_age": "Reifenalter"},
    "en": {"tuv": "Inspection", "service": "Service", "tires": "Tire change", "ins_change": "Insurance switch", "ins_km": "Annual mileage", "ins_start": "Start odometer", "tire_age": "Tire age"},
}
SEASONS = {
    "de": {"winter": "Winterreifen", "summer": "Sommerreifen", "allseason": "Allwetterreifen"},
    "en": {"winter": "winter tires", "summer": "summer tires", "allseason": "all-season tires"},
}
TEXTS: dict[str, dict[str, str]] = {
    "de": {
        "soon_title": "🔧 {vehicle}: {item} bald fällig",
        "overdue_title": "⚠️ {vehicle}: {item} überfällig",
        "tires_soon_title": "🛞 {vehicle}: Bald auf {season} wechseln",
        "tires_overdue_title": "🛞 {vehicle}: Wechsel auf {season} überfällig",
        "ins_change_title": "📄 {vehicle}: Versicherung prüfen",
        "ins_change_body": "Stichtag zum Wechseln oder Kündigen: {date} (in {n} Tagen).",
        "ins_change_late": "Der Stichtag zum Wechseln oder Kündigen war am {date} (vor {n} Tagen).",
        "ins_change_today": "Heute ist der Stichtag zum Wechseln oder Kündigen.",
        "tire_age_soon_title": "🛞 {vehicle}: {name} werden bald zu alt",
        "tire_age_overdue_title": "🛞 {vehicle}: {name} sind zu alt",
        "tire_age_soon_body": "Hergestellt im {made}. Das Höchstalter von {years} Jahren ist im {due} erreicht (in {n} Tagen).",
        "tire_age_overdue_body": "Hergestellt im {made}. Das Höchstalter von {years} Jahren ist seit {n} Tagen überschritten.",
        "ins_start_title": "🛣️ {vehicle}: Neues Versicherungsjahr",
        "ins_start_body": "Bitte den Kilometerstand zum {date} eintragen, damit die Laufleistung stimmt.",
        "ins_start_guess": " Geschätzt: {km} km.",
        "due_in_month": "Fällig im {month} (in {n} Tagen)",
        "due_last_day": "Fällig im {month}: heute ist der letzte Tag",
        "ins_km_soon_title": "🛣️ {vehicle}: Jahreslaufleistung wird knapp",
        "ins_km_soon_body": "Bisher {used} von {limit} km, Hochrechnung bis Jahresende: {projected} km.",
        "ins_km_soon_date": " Das Limit ist voraussichtlich am {date} erreicht.",
        "ins_km_over_title": "🛣️ {vehicle}: Jahreslaufleistung überschritten",
        "ins_km_over_body": "{used} von {limit} km gefahren. Bitte bei der Versicherung melden oder anpassen.",
        "due_on": "Fällig am {date} (in {n} Tagen)",
        "due_today": "Heute fällig",
        "due_late": "Seit {n} Tagen überfällig",
        "km_left": "Noch {km} km",
        "km_left_eta": "Noch {km} km (ca. {n} Tagen)",
        "km_over": "{km} km überschritten",
        "tires_due_on": "Empfohlen ab {date} (in {n} Tagen)",
        "tires_late": "Empfohlen seit {date} ({n} Tage)",
        "and": " · ",
    },
    "en": {
        "soon_title": "🔧 {vehicle}: {item} due soon",
        "overdue_title": "⚠️ {vehicle}: {item} overdue",
        "tires_soon_title": "🛞 {vehicle}: Switch to {season} soon",
        "tires_overdue_title": "🛞 {vehicle}: Switch to {season} overdue",
        "ins_change_title": "📄 {vehicle}: Check your insurance",
        "ins_change_body": "Deadline to switch or cancel: {date} (in {n} days).",
        "ins_change_late": "The deadline to switch or cancel was {date} ({n} days ago).",
        "ins_change_today": "Today is the deadline to switch or cancel.",
        "tire_age_soon_title": "🛞 {vehicle}: {name} are getting old",
        "tire_age_overdue_title": "🛞 {vehicle}: {name} are too old",
        "tire_age_soon_body": "Made in {made}. The maximum age of {years} years is reached in {due} (in {n} days).",
        "tire_age_overdue_body": "Made in {made}. The maximum age of {years} years was passed {n} days ago.",
        "ins_start_title": "🛣️ {vehicle}: New insurance year",
        "ins_start_body": "Please enter the odometer reading on {date} so the annual mileage is right.",
        "ins_start_guess": " Estimated: {km} km.",
        "due_in_month": "Due in {month} (in {n} days)",
        "due_last_day": "Due in {month}: today is the last day",
        "ins_km_soon_title": "🛣️ {vehicle}: Annual mileage running low",
        "ins_km_soon_body": "So far {used} of {limit} km, projected by year end: {projected} km.",
        "ins_km_soon_date": " The limit will probably be reached on {date}.",
        "ins_km_over_title": "🛣️ {vehicle}: Annual mileage exceeded",
        "ins_km_over_body": "{used} of {limit} km driven. Tell your insurer or adjust the limit.",
        "due_on": "Due {date} (in {n} days)",
        "due_today": "Due today",
        "due_late": "Overdue by {n} days",
        "km_left": "{km} km left",
        "km_left_eta": "{km} km left (about {n} days)",
        "km_over": "{km} km over",
        "tires_due_on": "Recommended from {date} (in {n} days)",
        "tires_late": "Recommended since {date} ({n} days)",
        "and": " · ",
    },
}

# Meldungen beim automatischen Einlesen von Belegen (inbox.py)
RECEIPT_TEXTS: dict[str, dict[str, str]] = {
    "de": {
        "off": "{file}: Das Tankbuch ist für dieses Fahrzeug ausgeschaltet.",
        "no_km": "{file}: Dieses Fahrzeug hat noch keinen Kilometerstand, bitte zuerst eintragen.",
        "incomplete": "{file}: Liter oder Preis nicht erkannt, bitte diesen Tankstopp von Hand eintragen.",
        "duplicate": "{file}: schon im Tankbuch, übersprungen.",
        "note": "Beleg-Import ({file}), Kilometerstand geschätzt",
        "added": "{file}: {liters} L, {price} am {date} eingetragen. Der Kilometerstand ist nur geschätzt (aktueller Stand), bitte im Tankbuch korrigieren.",
        "not_saved": "{file}: konnte nicht gespeichert werden.",
        "unreadable": "{file}: kein lesbarer Beleg (oder zu groß).",
    },
    "en": {
        "off": "{file}: the fuel log is switched off for this vehicle.",
        "no_km": "{file}: this vehicle has no odometer reading yet, set one first.",
        "incomplete": "{file}: liters or price could not be read, please add this fuel stop by hand.",
        "duplicate": "{file}: already in the fuel log, skipped.",
        "note": "Receipt import ({file}), odometer estimated",
        "added": "{file}: {liters} L, {price} on {date} added. The odometer is only estimated (current reading), please correct it in the fuel log.",
        "not_saved": "{file}: could not be saved.",
        "unreadable": "{file}: not a readable receipt (or too large).",
    },
}


def resolve_language(hass: HomeAssistant, setting: str) -> str:
    """„auto“ = Sprache von Home Assistant; nur Deutsch und Englisch haben eigene Texte."""
    lang = (hass.config.language if setting in (None, "", "auto") else setting) or "en"
    return "de" if str(lang).lower().startswith("de") else "en"


def fmt_date(lang: str, value: Any) -> str:
    day = value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
    return day.strftime("%d.%m.%Y") if lang == "de" else day.strftime("%d %b %Y")


MONTHS = {
    "de": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"],
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
}


def fmt_month(lang: str, value: Any) -> str:
    day = value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
    return f"{MONTHS.get(lang, MONTHS['en'])[day.month - 1]} {day.year}"


def fmt_km(lang: str, value: float) -> str:
    text = f"{round(value):,}"
    return text.replace(",", ".") if lang == "de" else text


def _t(lang: str, key: str, **params: Any) -> str:
    return TEXTS.get(lang, TEXTS["en"])[key].format(**params)



def receipt_text(lang: str, key: str, **params: Any) -> str:
    return RECEIPT_TEXTS[lang][key].format(**params)


def item_label(lang: str, item: dict[str, Any]) -> str:
    if item["kind"] in ("custom", "tire_age"):
        return item.get("name") or "?"
    return ITEM_NAMES[lang][item["kind"]]


def when_text(lang: str, item: dict[str, Any]) -> str:
    """Wann ist es fällig? Datum und/oder Kilometer in einem Satz."""
    parts: list[str] = []
    days = item.get("days_left")
    if days is not None and item.get("due_date"):
        if item["kind"] == "tires":
            key = "tires_late" if days < 0 else "tires_due_on"
            parts.append(_t(lang, key, date=fmt_date(lang, item["due_date"]), n=abs(days)))
        elif days < 0:
            parts.append(_t(lang, "due_late", n=-days))
        elif item["kind"] == "tuv":
            month = fmt_month(lang, item["due_date"])
            parts.append(_t(lang, "due_last_day", month=month) if days == 0 else _t(lang, "due_in_month", month=month, n=days))
        elif days == 0:
            parts.append(_t(lang, "due_today"))
        else:
            parts.append(_t(lang, "due_on", date=fmt_date(lang, item["due_date"]), n=days))
    km = item.get("km_left")
    if km is not None:
        if km <= 0:
            parts.append(_t(lang, "km_over", km=fmt_km(lang, -km)))
        elif item.get("forecast_days") is not None:
            parts.append(_t(lang, "km_left_eta", km=fmt_km(lang, km), n=item["forecast_days"]))
        else:
            parts.append(_t(lang, "km_left", km=fmt_km(lang, km)))
    return _t(lang, "and").join(parts)


def build_notification(lang: str, vehicle: str, item: dict[str, Any], kind: str) -> tuple[str, str]:
    """Titel und Text. kind: "soon" oder "overdue"."""
    k = item["kind"]
    if k == "tires":
        target = item["target"]
        if target == "summer" and item.get("summer_type") == "allseason":
            target = "allseason"
        season = SEASONS[lang][target]
        return _t(lang, f"tires_{kind}_title", vehicle=vehicle, season=season), when_text(lang, item)
    if k == "tire_age":
        params = {"vehicle": vehicle, "name": item["name"], "made": fmt_month(lang, item["made"]), "years": item["max_age"],
                  "due": fmt_month(lang, item["due_date"]), "n": abs(item["days_left"])}
        return _t(lang, f"tire_age_{kind}_title", **params), _t(lang, f"tire_age_{kind}_body", **params)
    if k == "ins_start":
        body = _t(lang, "ins_start_body", date=fmt_date(lang, item["start_date"]))
        if item.get("start_km") is not None:
            body += _t(lang, "ins_start_guess", km=fmt_km(lang, item["start_km"]))
        return _t(lang, "ins_start_title", vehicle=vehicle), body
    if k == "ins_change":
        days = item["days_left"]
        body = (
            _t(lang, "ins_change_today")
            if days == 0
            else _t(lang, "ins_change_late" if days < 0 else "ins_change_body", date=fmt_date(lang, item["due_date"]), n=abs(days))
        )
        return _t(lang, "ins_change_title", vehicle=vehicle), body
    if k == "ins_km":
        params = {
            "used": fmt_km(lang, item["used"]),
            "limit": fmt_km(lang, item["limit"]),
            "projected": fmt_km(lang, item["projected"] or 0),
        }
        if kind == "overdue":
            return _t(lang, "ins_km_over_title", vehicle=vehicle), _t(lang, "ins_km_over_body", **params)
        body = _t(lang, "ins_km_soon_body", **params)
        if item.get("exceed_date"):
            body += _t(lang, "ins_km_soon_date", date=fmt_date(lang, item["exceed_date"]))
        return _t(lang, "ins_km_soon_title", vehicle=vehicle), body
    return (
        _t(lang, f"{kind}_title", vehicle=vehicle, item=item_label(lang, item)),
        when_text(lang, item),
    )
