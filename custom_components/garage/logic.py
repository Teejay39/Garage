"""Reine Rechenlogik der Garage (ohne Home Assistant, damit sie sich einfach testen lässt)."""
from __future__ import annotations

import calendar
import math
from datetime import date, timedelta
from typing import Any

from .const import DEFAULT_CANCEL_MD, INSURANCE_WARN_RATIO

DEFAULT_DATE_HORIZON_DAYS = 365  # Balkenlänge, wenn kein Intervall bekannt ist
DEFAULT_KM_HORIZON = 15000
MIN_SPAN_DAYS = 30  # so viele Tage Verlauf braucht die Prognose


# ---------------------------- Datum ----------------------------
def parse_date(value: Any) -> date | None:
    if not value:
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def month_end(day: date) -> date:
    """Letzter Tag des Monats (der TÜV gilt bis zum Ende des Monats)."""
    return date(day.year, day.month, calendar.monthrange(day.year, day.month)[1])


def parse_month_end(value: Any) -> date | None:
    """Akzeptiert "2027-03" oder ein volles Datum und gibt den letzten Tag des Monats zurück."""
    if not value:
        return None
    text = str(value).strip()
    if len(text) == 7 and text[4] == "-":
        try:
            return month_end(date(int(text[:4]), int(text[5:7]), 1))
        except ValueError:
            return None
    parsed = parse_date(value)
    return month_end(parsed) if parsed else None


def add_months(day: date, months: int) -> date:
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def valid_md(value: Any) -> bool:
    """Ist das ein gültiger Tag im Format MM-TT (z. B. 11-30)?"""
    try:
        month, day = str(value).strip().split("-")
        date(2000, int(month), int(day))
        return len(month) <= 2 and len(day) <= 2
    except (ValueError, TypeError):
        return False


def parse_md(value: Any, default: str) -> tuple[int, int]:
    text = value if valid_md(value) else default
    month, day = str(text).strip().split("-")
    return int(month), int(day)


def md_date(year: int, md: tuple[int, int]) -> date:
    month, day = md
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def next_md(md: tuple[int, int], today: date) -> date:
    """Nächstes Auftreten des Tages (heute zählt mit)."""
    candidate = md_date(today.year, md)
    return candidate if candidate >= today else md_date(today.year + 1, md)


def prev_md(md: tuple[int, int], today: date) -> date:
    """Letztes Auftreten des Tages (heute zählt mit)."""
    candidate = md_date(today.year, md)
    return candidate if candidate <= today else md_date(today.year - 1, md)


# ---------------------------- Kilometer ----------------------------
def log_km(log: list[dict[str, Any]], today: date, km: float) -> None:
    """Kilometerstand im Verlauf festhalten (ein Eintrag pro Tag, der letzte gewinnt)."""
    entry = {"d": today.isoformat(), "km": round(km)}
    if log and log[-1].get("d") == entry["d"]:
        log[-1] = entry
    else:
        log.append(entry)
    cutoff = (today - timedelta(days=800)).isoformat()
    log[:] = [e for e in log if str(e.get("d", "")) >= cutoff]


def km_at(log: list[dict[str, Any]], day: date, fallback: float | None) -> float | None:
    """Kilometerstand an einem Tag: letzter Eintrag am oder vor dem Tag, sonst der Rückfallwert."""
    best = None
    for entry in log:
        d = parse_date(entry.get("d"))
        if d and d <= day and entry.get("km") is not None and (best is None or d >= best[0]):
            best = (d, float(entry["km"]))
    return best[1] if best else fallback


def avg_km_per_day(
    log: list[dict[str, Any]], today: date, est_year_km: float | None = None
) -> float | None:
    """Durchschnitt der letzten 12 Monate; ohne genug Verlauf die eigene Schätzung pro Jahr."""
    points = []
    for entry in log:
        d = parse_date(entry.get("d"))
        if d and entry.get("km") is not None and d <= today and (today - d).days <= 365:
            points.append((d, float(entry["km"])))
    points.sort()
    if len(points) >= 2:
        span = (points[-1][0] - points[0][0]).days
        gained = points[-1][1] - points[0][1]
        if span >= MIN_SPAN_DAYS and gained >= 0:
            return gained / span
    if est_year_km and est_year_km > 0:
        return float(est_year_km) / 365
    return None


# ---------------------------- Fälligkeiten ----------------------------
def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def evaluate(
    due_date: date | None,
    due_km: float | None,
    odometer: float | None,
    avg_per_day: float | None,
    today: date,
    warn_days: int,
    warn_km: int,
    interval_months: int | None = None,
    interval_km: int | None = None,
) -> dict[str, Any]:
    """Status einer Fälligkeit nach Datum und/oder Kilometern."""
    days_left = (due_date - today).days if due_date else None
    km_left = round(due_km - odometer) if due_km is not None and odometer is not None else None
    forecast_days = None
    if km_left is not None and km_left > 0 and avg_per_day and avg_per_day > 0:
        forecast_days = math.ceil(km_left / avg_per_day)

    if days_left is None and km_left is None:
        return {
            "status": "unset", "days_left": None, "km_left": None, "forecast_days": None,
            "eta_days": None, "basis": None, "fraction": 1.0,
        }

    # Was tritt zuerst ein?
    candidates = []
    if days_left is not None:
        candidates.append((days_left, "date"))
    if km_left is not None:
        candidates.append((km_left if km_left <= 0 else (forecast_days if forecast_days is not None else 10**9), "km"))
    eta, basis = min(candidates, key=lambda c: c[0])
    eta_days = eta if eta < 10**9 else None

    overdue = (days_left is not None and days_left < 0) or (km_left is not None and km_left <= 0)
    soon = (
        (days_left is not None and days_left <= warn_days)
        or (km_left is not None and km_left <= warn_km)
        or (forecast_days is not None and forecast_days <= warn_days)
    )
    status = "overdue" if overdue else "soon" if soon else "ok"

    fractions = []
    if days_left is not None:
        horizon = interval_months * 30.44 if interval_months else DEFAULT_DATE_HORIZON_DAYS
        fractions.append(days_left / horizon)
    if km_left is not None:
        fractions.append(km_left / (interval_km or DEFAULT_KM_HORIZON))
    return {
        "status": status,
        "days_left": days_left,
        "km_left": km_left,
        "forecast_days": forecast_days,
        "eta_days": eta_days,
        "basis": basis,
        "fraction": round(_clamp(min(fractions)), 3),
    }


# ---------------------------- Reifenwechsel ----------------------------
def expected_season(today: date, winter_md: tuple[int, int], summer_md: tuple[int, int]) -> str:
    """Welche Reifen sollten heute drauf sein? (Winter ab winter_md bis summer_md im Frühjahr)"""
    if today >= md_date(today.year, winter_md) or today < md_date(today.year, summer_md):
        return "winter"
    return "summer"


def tires_due(
    current: str,
    today: date,
    winter_md: tuple[int, int],
    summer_md: tuple[int, int],
    warn_days: int,
) -> dict[str, Any]:
    """Wann ist der nächste Wechsel? Stimmt die Saison nicht, ist er schon (über)fällig."""
    current = current if current in ("winter", "summer") else "summer"
    expected = expected_season(today, winter_md, summer_md)
    if current != expected:
        # Der Wechsel wäre zum Beginn der aktuellen Saison fällig gewesen
        due = prev_md(winter_md if expected == "winter" else summer_md, today)
    else:
        due = next_md(summer_md if expected == "winter" else winter_md, today)
    result = evaluate(due, None, None, None, today, warn_days, 0)
    result["fraction"] = round(_clamp(result["days_left"] / 183), 3)
    result.update({"current": current, "expected": expected, "due_date": due.isoformat(),
                   "target": "winter" if current == "summer" else "summer"})
    return result


# ---------------------------- Reifenalter ----------------------------
def tire_age(made: date, max_age_years: int, today: date, warn_days: int) -> dict[str, Any]:
    """Alter eines Reifensatzes (nach Herstellmonat) und wann das Höchstalter erreicht ist."""
    due = month_end(add_months(made, max_age_years * 12))
    result = evaluate(due, None, None, None, today, warn_days, 0, max_age_years * 12)
    age_months = max((today.year - made.year) * 12 + today.month - made.month, 0)
    result.update({"made": made.isoformat(), "age_months": age_months, "max_age": max_age_years, "due_date": due.isoformat()})
    return result


def dot_to_month(code: Any) -> date | None:
    """DOT-Nummer (Woche + Jahr, z. B. 2321) in den Herstellmonat umrechnen."""
    text = str(code or "").strip()
    if len(text) != 4 or not text.isdigit():
        return None
    week, year = int(text[:2]), 2000 + int(text[2:])
    if not 1 <= week <= 53:
        return None
    month = min(12, max(1, math.ceil(week * 12 / 52.18)))
    return month_end(date(year, month, 1))


# ---------------------------- Versicherung ----------------------------
def insurance_change_due(ins: dict[str, Any], today: date) -> date:
    """Nächster Stichtag zum Wechseln/Kündigen; ein bestätigter Termin zählt nicht mehr."""
    md = parse_md(ins.get("cancel_md"), DEFAULT_CANCEL_MD)
    due = next_md(md, today)
    ack = parse_date(ins.get("change_ack"))
    if ack and due <= ack:
        due = next_md(md, ack + timedelta(days=1))
    return due


def insurance_mileage(
    ins: dict[str, Any], odometer: float | None, avg_per_day: float | None, today: date
) -> dict[str, Any] | None:
    """Jahreslaufleistung: bisher gefahren, Rest, Hochrechnung bis zum Ende des Versicherungsjahres."""
    limit = ins.get("limit_km")
    if not ins.get("enabled") or not limit:
        return None
    start, start_km = parse_date(ins.get("start_date")), ins.get("start_km")
    if start is None or start_km is None or odometer is None:
        return {"status": "unset", "limit": limit}
    end = add_months(start, 12)
    elapsed = max((today - start).days, 0)
    used = max(0, round(odometer - start_km))
    remaining = limit - used
    days_to_end = (end - today).days
    pace = used / elapsed if elapsed >= MIN_SPAN_DAYS else avg_per_day
    projected = round(used + pace * max(days_to_end, 0)) if pace is not None else None
    exceed_date = None
    if remaining <= 0:
        exceed_date = today
    elif pace and pace > 0 and projected is not None and projected > limit:
        exceed_date = today + timedelta(days=math.ceil(remaining / pace))
    if used > limit:
        status = "overdue"
    elif (projected is not None and projected > limit) or used >= INSURANCE_WARN_RATIO * limit:
        status = "soon"
    else:
        status = "ok"
    return {
        "status": status,
        "limit": limit,
        "used": used,
        "remaining": remaining,
        "projected": projected,
        "exceed_date": exceed_date.isoformat() if exceed_date else None,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "days_to_end": days_to_end,
        "fraction": round(_clamp(remaining / limit), 3),
    }


def roll_insurance_year(
    ins: dict[str, Any], log: list[dict[str, Any]], odometer: float | None, today: date
) -> bool:
    """Neues Versicherungsjahr: Startdatum und Start-Kilometer automatisch weiterschieben."""
    start = parse_date(ins.get("start_date"))
    if not ins.get("enabled") or start is None:
        return False
    changed = False
    while add_months(start, 12) <= today:
        start = add_months(start, 12)
        km = km_at(log, start, odometer)
        ins["start_date"] = start.isoformat()
        ins["start_km"] = round(km) if km is not None else ins.get("start_km")
        ins["start_pending"] = True  # die Karte fragt nach dem tatsächlichen Kilometerstand
        changed = True
    return changed


# ---------------------------- Kosten ----------------------------
def parse_cost(value: Any, high: float = 1_000_000) -> float | None:
    """Betrag auf Cent runden; leer, ungültig oder außerhalb von 0 … high ergibt None."""
    if value is None or value == "":
        return None
    try:
        amount = round(float(str(value).replace(",", ".")), 2)
    except (TypeError, ValueError):
        return None
    if math.isnan(amount) or not 0 <= amount <= high:
        return None
    return amount


def cost_summary(entries: list[dict[str, Any]], today: date) -> dict[str, Any]:
    """Summen der Kosten: gesamt, im laufenden Jahr und in den letzten 12 Monaten."""
    since = add_months(today, -12)
    total = year = last_12m = 0.0
    with_cost = 0
    for entry in entries:
        cost = entry.get("cost")
        if cost is None:
            continue
        with_cost += 1
        total += cost
        day = parse_date(entry.get("date"))
        if day is None or day > today:
            continue
        if day.year == today.year:
            year += cost
        if day > since:
            last_12m += cost
    return {
        "total": round(total, 2),
        "year": round(year, 2),
        "last_12m": round(last_12m, 2),
        "count": len(entries),
        "with_cost": with_cost,
    }


def merge_cost_summaries(*parts: dict[str, Any]) -> dict[str, Any]:
    """Mehrere Kostensummen (z. B. Wartung und Tanken) zu einer zusammenzählen."""
    result = {key: round(sum(part[key] for part in parts), 2) for key in ("total", "year", "last_12m")}
    result["count"] = sum(part["count"] for part in parts)
    result["with_cost"] = sum(part["with_cost"] for part in parts)
    return result
