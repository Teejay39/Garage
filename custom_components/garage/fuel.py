"""Tankbuch: Einträge prüfen und den Verbrauch nach der Volltank-Methode berechnen (ohne Home Assistant)."""
from __future__ import annotations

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


def fuel_view(enabled: bool, log: list[dict[str, Any]], recent: int = FUEL_RECENT) -> dict[str, Any]:
    """Was die Karte über das Tankbuch braucht: Kennzahlen und die letzten Tankstopps (neueste zuerst)."""
    stats = fuel_stats(log)
    per_entry = stats.pop("per_entry")
    entries = [
        {**e, "l_100km": per_entry.get(e["id"]),
         "price_l": round(e["price"] / e["liters"], 3) if e["price"] is not None else None}
        for e in reversed(sort_log(log)[-recent:])
    ]
    return {"enabled": enabled, **stats, "recent": entries}
