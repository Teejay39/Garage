"""Tankbuch: Einträge prüfen und den Verbrauch nach der Volltank-Methode berechnen (ohne Home Assistant)."""
from __future__ import annotations

import re
from datetime import date
from typing import Any
from uuid import uuid4

from .logic import parse_date

FUEL_MAX = 500  # so viele Tankstopps pro Fahrzeug werden aufgehoben
FUEL_RECENT = 5  # so viele Tankstopps zeigt die Karte


def _float(value: Any, low: float, high: float) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if low <= number <= high else None


def fuel_entry(raw: dict[str, Any], entry_id: str | None = None) -> dict[str, Any] | None:
    """Einen Tankstopp prüfen. Datum, Kilometerstand und Liter sind Pflicht, der Preis ist der Gesamtbetrag."""
    day = parse_date(raw.get("date"))
    km = _float(raw.get("km"), 0, 10_000_000)
    liters = _float(raw.get("liters"), 0.01, 1000)
    if day is None or km is None or liters is None:
        return None
    price = raw.get("price")
    price = None if price in (None, "") else _float(price, 0, 100_000)
    return {
        "id": str(entry_id or raw.get("id") or f"f{uuid4().hex[:8]}"),
        "date": day.isoformat(),
        "km": round(km),
        "liters": round(liters, 2),
        "price": round(price, 2) if price is not None else None,
        "full": raw.get("full") is not False,
        "missed": raw.get("missed") is True,
        "note": str(raw.get("note") or "").strip()[:200],
    }


def clean_log(raw: Any) -> list[dict[str, Any]]:
    """Gespeicherte Einträge einlesen, sortiert nach Datum und Kilometerstand."""
    entries = [e for e in (fuel_entry(x) for x in (raw or []) if isinstance(x, dict)) if e]
    return sort_log(entries)[-FUEL_MAX:]


def sort_log(log: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(log, key=lambda e: (e["date"], e["km"]))


def fuel_stats(log: list[dict[str, Any]]) -> dict[str, Any]:
    """Verbrauch nach der Volltank-Methode.

    Ein Intervall reicht von einem Volltanken bis zum nächsten. Teilbetankungen dazwischen
    werden auf das nächste Volltanken aufgeschlagen. Vor dem ersten Volltanken lässt sich nichts rechnen.
    """
    entries = sort_log(log)
    per_entry: dict[str, float] = {}
    total_liters = total_km = 0.0
    priced_cost = priced_km = 0.0
    last: float | None = None
    prev_full: dict[str, Any] | None = None
    liters = 0.0
    cost: float | None = 0.0
    for entry in entries:
        if entry.get("missed"):
            # Davor fehlt ein Tankstopp: Der Abstand bis hierher ist nicht zu berechnen und bleibt außen vor.
            prev_full = entry if entry["full"] else None
            liters, cost = 0.0, 0.0
            continue
        if prev_full is None:
            if entry["full"]:
                prev_full = entry
            continue
        liters += entry["liters"]
        cost = None if cost is None or entry["price"] is None else cost + entry["price"]
        if not entry["full"]:
            continue
        distance = entry["km"] - prev_full["km"]
        if distance > 0:
            value = round(liters / distance * 100, 2)
            per_entry[entry["id"]] = value
            last = value
            total_liters += liters
            total_km += distance
            if cost is not None:
                priced_cost += cost
                priced_km += distance
        prev_full, liters, cost = entry, 0.0, 0.0

    prices = [e for e in entries if e["price"] is not None]
    last_priced = prices[-1] if prices else None
    return {
        "avg_l_100km": round(total_liters / total_km * 100, 2) if total_km else None,
        "last_l_100km": last,
        "cost_100km": round(priced_cost / priced_km * 100, 2) if priced_km else None,
        "km_tracked": round(total_km),
        "total_liters": round(sum(e["liters"] for e in entries), 2),
        "total_cost": round(sum(e["price"] for e in prices), 2) if prices else None,
        "last_price_l": round(last_priced["price"] / last_priced["liters"], 3) if last_priced else None,
        "count": len(entries),
        "per_entry": per_entry,
    }


# ---------------------------- Plausibilität ----------------------------
KM_JUMP = 3000  # so weit darf der Stand seit dem letzten Tanken steigen, ohne dass es auffällt
CONSUMPTION_HIGH = 1.5  # Verbrauch über dem 1,5-fachen des Durchschnitts fällt auf
CONSUMPTION_LOW = 0.6  # und unter dem 0,6-fachen (oft ein vergessener Tankstopp davor oder ein Tippfehler)
PRICE_L_RANGE = (0.5, 4.0)  # Literpreis in Währungseinheiten, außerhalb davon ist es sehr wahrscheinlich ein Tippfehler
PRICE_L_DEVIATION = 0.4  # und mehr als 40 % Abweichung vom letzten Literpreis


TANK_TOLERANCE = 1.05  # ein paar Prozent mehr als das Tankvolumen sind normal (Zapfpistole, Tankvolumen ist nur ein Richtwert)
TANK_LITERS_MAX = 500


def fuel_warnings(before: list[dict[str, Any]], entry: dict[str, Any], tank: float | None = None) -> list[str]:
    """Hinweise zu einem neuen oder geänderten Tankstopp. Gespeichert wird er trotzdem, die Karte zeigt nur den Hinweis.

    `before` ist das Tankbuch ohne diesen Eintrag. Codes: km_lower, km_jump, l100_high, l100_low, price_odd, over_tank (nur mit Tankvolumen).
    """
    others = [e for e in sort_log(before) if e["id"] != entry["id"]]
    found: list[str] = []
    earlier = [e for e in others if (e["date"], e["km"]) <= (entry["date"], entry["km"])]
    later = [e for e in others if e not in earlier]
    previous = earlier[-1] if earlier else None
    after = later[0] if later else None
    if (previous and entry["km"] < previous["km"]) or (after and entry["km"] > after["km"]):
        found.append("km_lower")
    elif previous and entry["km"] - previous["km"] > KM_JUMP:
        found.append("km_jump")

    base = fuel_stats(others)["avg_l_100km"]
    now = fuel_stats(others + [entry])["per_entry"].get(entry["id"])
    if base and now:
        if now > base * CONSUMPTION_HIGH:
            found.append("l100_high")
        elif now < base * CONSUMPTION_LOW:
            found.append("l100_low")

    if tank and entry["liters"] > tank * TANK_TOLERANCE:
        found.append("over_tank")

    if entry["price"] is not None:
        per_l = entry["price"] / entry["liters"]
        priced = [e for e in others if e["price"] is not None]
        last_l = priced[-1]["price"] / priced[-1]["liters"] if priced else None
        if not PRICE_L_RANGE[0] <= per_l <= PRICE_L_RANGE[1] or (
            last_l and abs(per_l - last_l) / last_l > PRICE_L_DEVIATION
        ):
            found.append("price_odd")
    return found


def tank_liters(raw: Any) -> float | None:
    """Tankvolumen eines Fahrzeugs in Litern (optional)."""
    value = _float(raw, 1, TANK_LITERS_MAX)
    return round(value, 1) if value is not None else None


def rest_before(entry: dict[str, Any], tank: float | None) -> float | None:
    """Geschätzte Restmenge im Tank vor einem Volltanken: Tankvolumen minus getankte Liter.

    Nur für Volltankungen und nur mit Tankvolumen; ein Richtwert, weil das Tankvolumen selbst nur ein Richtwert ist.
    """
    if not tank or not entry["full"] or entry["liters"] > tank * TANK_TOLERANCE:
        return None
    return round(max(tank - entry["liters"], 0), 1)


def fuel_view(
    enabled: bool, log: list[dict[str, Any]], recent: int = FUEL_RECENT, tank: float | None = None
) -> dict[str, Any]:
    """Was die Karte über das Tankbuch braucht: Kennzahlen und die letzten Tankstopps (neueste zuerst)."""
    stats = fuel_stats(log)
    per_entry = stats.pop("per_entry")
    entries = [
        {**e, "l_100km": per_entry.get(e["id"]),
         "price_l": round(e["price"] / e["liters"], 3) if e["price"] is not None else None,
         "rest_l": rest_before(e, tank)}
        for e in reversed(sort_log(log)[-recent:])
    ]
    avg = stats["avg_l_100km"]
    range_km = round(tank / avg * 100, -1) if tank and avg else None  # grob auf 10 km, es ist eine Schätzung
    return {"enabled": enabled, **stats, "tank_liters": tank, "range_km": int(range_km) if range_km else None, "recent": entries}


# ---------------------------- Belege (PDF) einlesen ----------------------------
RECEIPT_MAX_BYTES = 3_000_000  # als Base64 bleibt das unter dem 4-MB-Limit des HA-WebSockets
RECEIPT_MAX_PAGES = 3
RECEIPT_MAX_IMAGES = 4

_NUM = r"(\d{1,6}(?:[.,]\d{1,3})?)"
_RE_DATE = re.compile(r"(?<!\d)(\d{1,2})\.(\d{1,2})\.(\d{4}|\d{2})(?!\d)")
_RE_ISO = re.compile(r"(?<!\d)(20\d{2})-(\d{2})-(\d{2})(?!\d)")
_RE_LITERS = [
    re.compile(r"Menge\s*:?\s*" + _NUM + r"\s*(?:L|Liter)\b", re.I),
    re.compile(_NUM + r"\s*(?:Liter|L)\b(?!\w)", re.I),
]
_RE_TOTAL = re.compile(r"(?:Gesamt(?:betrag)?|TOTAL|Betrag|Summe)\s*:?\s*" + _NUM + r"\s*(?:EUR|€)", re.I)
_RE_MONEY = re.compile(_NUM + r"\s*(?:EUR|€)", re.I)


def _to_float(text: str) -> float | None:
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return None


def _valid_day(day: int, month: int, year: int) -> str | None:
    if year < 100:
        year += 2000
    try:
        found = date(year, month, day)
    except ValueError:
        return None
    return found.isoformat() if 2000 <= found.year <= 2100 else None


def parse_receipt_text(text: str) -> dict[str, Any]:
    """Datum, Liter und Gesamtpreis aus dem Text eines Tankbelegs holen (Pace, Tankstar und ähnliche).

    Gibt nur zurück, was sicher gefunden wurde; der Kilometerstand steht auf solchen Belegen nicht.
    """
    text = text.replace("\u00a0", " ")
    result: dict[str, Any] = {}

    labelled = re.search(r"Datum\s*:?\s*(\d{1,2})\.(\d{1,2})\.(\d{4}|\d{2})", text, re.I)
    candidates = [labelled] if labelled else []
    candidates += list(_RE_DATE.finditer(text))
    for match in candidates:
        day = _valid_day(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        if day:
            result["date"] = day
            break
    else:
        iso = _RE_ISO.search(text)
        if iso:
            day = _valid_day(int(iso.group(3)), int(iso.group(2)), int(iso.group(1)))
            if day:
                result["date"] = day

    for pattern in _RE_LITERS:
        for match in pattern.finditer(text):
            value = _to_float(match.group(1))
            if value is not None and 1 <= value <= 300:
                result["liters"] = round(value, 2)
                break
        if "liters" in result:
            break

    totals = [v for v in (_to_float(m.group(1)) for m in _RE_TOTAL.finditer(text)) if v is not None and 1 <= v <= 2000]
    if not totals:
        totals = [v for v in (_to_float(m.group(1)) for m in _RE_MONEY.finditer(text)) if v is not None and 1 <= v <= 2000]
        totals = [max(totals)] if totals else []
    if totals:
        result["price"] = round(totals[0], 2)
    return result


def receipt_date_from_name(name: str) -> str | None:
    """Manche Apps schreiben das Datum in den Dateinamen (z. B. ..._16_12_2026_06.21.36.pdf oder 20261216_receipt)."""
    match = re.search(r"(?<!\d)(\d{2})[_.-](\d{2})[_.-](20\d{2})(?!\d)", name)
    if match:
        return _valid_day(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    match = re.search(r"(?<!\d)(20\d{2})(\d{2})(\d{2})(?!\d)", name)
    if match:
        return _valid_day(int(match.group(3)), int(match.group(2)), int(match.group(1)))
    return None


def sanitize_receipt(raw: dict[str, Any]) -> dict[str, Any]:
    """Werte aus einer Erkennung (Text, Texterkennung oder KI) prüfen: nur Plausibles bleibt übrig."""
    result: dict[str, Any] = {}
    day = parse_date(raw.get("date"))
    if day and 2000 <= day.year <= 2100:
        result["date"] = day.isoformat()
    liters = _float(raw.get("liters"), 1, 300)
    if liters is not None:
        result["liters"] = round(liters, 2)
    price = _float(raw.get("price"), 1, 2000)
    if price is not None:
        result["price"] = round(price, 2)
    return result
