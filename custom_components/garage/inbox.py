"""Belege automatisch einlesen: Dienst `garage.import_receipt` und der Ordner `garage_receipts/<Fahrzeug>/`.

Jede Datei wird gelesen (wie im Formular) und, wenn Datum, Liter und Preis sicher da sind, als Tankstopp
eingetragen. Den Kilometerstand liefert der Beleg nicht: es gilt der aktuelle Stand des Fahrzeugs, markiert
in der Notiz, damit man ihn später korrigieren kann. Fertige Dateien wandern nach `erledigt/`, nicht
lesbare nach `fehler/`, doppelte Belege werden nicht noch einmal eingetragen.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .fuel import RECEIPT_MAX_BYTES
from .receipt import ai_extract, read_receipt

_LOGGER = logging.getLogger(__name__)

INBOX = "garage_receipts"
DONE, FAILED = "erledigt", "fehler"
SUFFIXES = {".pdf", ".jpg", ".jpeg", ".png"}
EVENT = "garage_receipt_imported"


def folder_name(vehicle: dict[str, Any]) -> str:
    """Ordnername eines Fahrzeugs: sein Name ohne Zeichen, die in Pfaden Ärger machen."""
    return re.sub(r'[\\/:*?"<>|]+', "_", str(vehicle["name"])).strip(" .") or str(vehicle["id"])


def _read(path: Path) -> tuple[bytes, str]:
    if path.stat().st_size > RECEIPT_MAX_BYTES:
        raise ValueError("too_large")
    return path.read_bytes(), datetime.fromtimestamp(path.stat().st_mtime).date().isoformat()


def _move(path: Path, folder: str) -> None:
    target = path.parent / folder
    target.mkdir(exist_ok=True)
    destination = target / path.name
    n = 1
    while destination.exists():
        destination = target / f"{path.stem}-{n}{path.suffix}"
        n += 1
    path.rename(destination)


def _notify(hass: HomeAssistant, vehicle: dict[str, Any], text: str) -> None:
    persistent_notification.async_create(hass, text, title=f"Garage: {vehicle['name']}", notification_id=f"garage_receipt_{uuid4().hex[:8]}")


async def async_import_file(hass: HomeAssistant, mgr: Any, vehicle: dict[str, Any], path: Path, move: bool) -> str:
    """Eine Datei einlesen. Gibt "imported", "duplicate" oder "failed" zurück und meldet das Ergebnis in HA."""
    outcome = "failed"
    try:
        raw, mtime = await hass.async_add_executor_job(_read, path)
        outcome = await async_import_bytes(hass, mgr, vehicle, raw, path.name, mtime)
    except Exception:  # noqa: BLE001  (Datei nicht lesbar oder zu groß)
        _LOGGER.debug("Beleg %s nicht lesbar", path, exc_info=True)
        _notify(hass, vehicle, f"{path.name}: not a readable receipt (or too large).")
        hass.bus.async_fire(EVENT, {"vehicle": vehicle["name"], "file": path.name, "result": "failed", "entry": None})
    if move:
        await hass.async_add_executor_job(_move, path, FAILED if outcome == "failed" else DONE)
    return outcome


async def async_import_bytes(
    hass: HomeAssistant, mgr: Any, vehicle: dict[str, Any], raw: bytes, name: str, mtime: str | None = None
) -> str:
    """Einen Beleg aus Bytes einlesen und eintragen. Meldet das Ergebnis in HA (Benachrichtigung und Ereignis)."""
    path = Path(name)
    outcome, message, entry = "failed", "", None
    try:
        if len(raw) > RECEIPT_MAX_BYTES:
            raise ValueError("too_large")
        mtime = mtime or dt_util.now().date().isoformat()
        result = await hass.async_add_executor_job(read_receipt, raw, path.name)
        images = result.pop("images", [])
        if images and mgr.receipt_ai_entity:
            found = await ai_extract(hass, mgr.receipt_ai_entity, images)
            result.update({k: v for k, v in found.items() if k not in result or k in ("liters", "price")})
        if not vehicle["fuel"]["enabled"]:
            message = f"{path.name}: the fuel log is switched off for this vehicle."
        elif vehicle["odometer"] is None:
            message = f"{path.name}: this vehicle has no odometer reading yet, set one first."
        elif "liters" not in result or "price" not in result:
            message = f"{path.name}: liters or price could not be read, please add this fuel stop by hand."
        else:
            day = result.get("date") or mtime
            same = [
                e for e in vehicle["fuel_log"]
                if e["date"] == day and abs(e["liters"] - result["liters"]) < 0.01 and e["price"] == result["price"]
            ]
            if same:
                outcome, message = "duplicate", f"{path.name}: already in the fuel log, skipped."
            else:
                note = f"Receipt import ({path.name}), odometer estimated"
                entry = await mgr.async_save_fuel(
                    vehicle["id"],
                    {"date": day, "km": vehicle["odometer"], "liters": result["liters"], "price": result["price"],
                     "full": True, "note": note[:200]},
                )
                if entry:
                    outcome = "imported"
                    message = (
                        f"{path.name}: {result['liters']} L, {result['price']} on {day} added. "
                        "The odometer is only estimated (current reading), please correct it in the fuel log."
                    )
                else:
                    message = f"{path.name}: could not be saved."
    except Exception:  # noqa: BLE001  (defekte Datei, zu groß, kein Beleg)
        _LOGGER.debug("Beleg %s nicht lesbar", path, exc_info=True)
        message = f"{path.name}: not a readable receipt (or too large)."
    _notify(hass, vehicle, message)
    hass.bus.async_fire(EVENT, {"vehicle": vehicle["name"], "file": path.name, "result": outcome, "entry": entry})
    return outcome


def _scan_folders(base: Path, vehicles: list[dict[str, Any]]) -> list[tuple[dict[str, Any], Path]]:
    """Legt die Ordner der Fahrzeuge mit Tankbuch an und gibt die neuen Dateien zurück (älteste zuerst)."""
    found: list[tuple[dict[str, Any], Path]] = []
    for vehicle in vehicles:
        if not vehicle["fuel"]["enabled"]:
            continue
        folder = base / folder_name(vehicle)
        folder.mkdir(parents=True, exist_ok=True)
        files = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in SUFFIXES]
        found += [(vehicle, p) for p in sorted(files, key=lambda p: p.stat().st_mtime)]
    return found


async def async_scan(hass: HomeAssistant, mgr: Any) -> int:
    """Alle Fahrzeug-Ordner prüfen. Gibt die Zahl der verarbeiteten Dateien zurück."""
    async with mgr.inbox_lock:  # nie zwei Durchläufe gleichzeitig, sonst würde eine Datei doppelt gelesen
        base = Path(hass.config.path(INBOX))
        todo = await hass.async_add_executor_job(_scan_folders, base, list(mgr.vehicles.values()))
        for vehicle, path in todo:
            await async_import_file(hass, mgr, vehicle, path, move=True)
        return len(todo)
