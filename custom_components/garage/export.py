"""CSV-Export von Tankbuch und Verlauf (ohne Home Assistant)."""
from __future__ import annotations

import csv
import io
from typing import Any

from .fuel import fuel_stats, sort_log

BOM = "\ufeff"  # damit Excel Umlaute richtig liest


def _safe(text: str) -> str:
    """Zellen, die mit = + - @ beginnen, würde eine Tabellenkalkulation als Formel lesen."""
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _number(value: Any, decimal: str) -> str:
    if value is None or value == "":
        return ""
    text = f"{value:.10g}" if isinstance(value, float) else str(value)
    return text.replace(".", decimal)


def _write(header: list[str], rows: list[list[str]], german: bool) -> str:
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";" if german else ",", lineterminator="\r\n")
    writer.writerow(header)
    writer.writerows(rows)
    return BOM + out.getvalue()


def fuel_csv(log: list[dict[str, Any]], german: bool = False) -> str:
    """Alle Tankstopps, ältester zuerst, mit Verbrauch und Literpreis."""
    dec = "," if german else "."
    per_entry = fuel_stats(log)["per_entry"]
    header = (
        ["Datum", "Kilometerstand", "Liter", "Preis gesamt", "Preis pro Liter", "Volltank", "l/100 km", "Notiz"]
        if german
        else ["Date", "Odometer", "Liters", "Total price", "Price per liter", "Full tank", "l/100 km", "Note"]
    )
    yes, no = ("ja", "nein") if german else ("yes", "no")
    rows = []
    for e in sort_log(log):
        per_l = round(e["price"] / e["liters"], 3) if e["price"] is not None else None
        rows.append([
            e["date"], _number(e["km"], dec), _number(e["liters"], dec), _number(e["price"], dec),
            _number(per_l, dec), yes if e["full"] else no, _number(per_entry.get(e["id"]), dec), _safe(e["note"]),
        ])
    return _write(header, rows, german)


_KINDS = {
    "tuv": ("TÜV", "Inspection (TÜV)"),
    "service": ("Service", "Service"),
    "tires": ("Reifenwechsel", "Tire change"),
    "ins_change": ("Versicherung", "Insurance"),
    "ins_start": ("Versicherungsbeginn", "Insurance start"),
}


def history_label(entry: dict[str, Any], german: bool) -> str:
    item = str(entry.get("item") or "")
    if item in _KINDS:
        return _KINDS[item][0 if german else 1]
    if item.startswith("tireage_"):
        return f"{'Neue Reifen' if german else 'New tires'}: {entry.get('name', '')}"
    return str(entry.get("name") or "")


def history_csv(entries: list[dict[str, Any]], german: bool = False) -> str:
    """Verlauf eines Fahrzeugs, ältester zuerst."""
    dec = "," if german else "."
    header = (
        ["Datum", "Eintrag", "Kilometerstand", "Kosten", "Notiz"]
        if german
        else ["Date", "Entry", "Odometer", "Cost", "Note"]
    )
    rows = [
        [e["date"], _safe(history_label(e, german)), _number(e.get("km"), dec), _number(e.get("cost"), dec), _safe(e.get("note") or "")]
        for e in sorted(entries, key=lambda h: (h["date"], h.get("at", "")))
    ]
    return _write(header, rows, german)
