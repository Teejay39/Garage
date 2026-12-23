from datetime import date

import pytest

from garage_pure import logic as L  # noqa: E402  (conftest legt das Paket an)

TODAY = date(2026, 12, 17)
WINTER, SUMMER = (10, 15), (4, 15)


# ---------- Datum ----------
def test_add_months_clamps_end_of_month():
    assert L.add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert L.add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert L.add_months(date(2026, 11, 15), 3) == date(2027, 2, 15)
    assert L.add_months(date(2026, 3, 10), 24) == date(2028, 3, 10)


@pytest.mark.parametrize("value,ok", [("11-30", True), ("1-5", True), ("02-30", False), ("13-01", False), ("abc", False), ("", False), (None, False)])
def test_valid_md(value, ok):
    assert L.valid_md(value) is ok


def test_next_and_prev_md():
    assert L.next_md((11, 30), TODAY) == date(2027, 11, 30)
    assert L.next_md((12, 17), TODAY) == TODAY  # heute zählt mit
    assert L.next_md((2, 29), date(2026, 1, 1)) == date(2026, 2, 28)  # kein Schaltjahr
    assert L.prev_md((10, 15), TODAY) == date(2026, 10, 15)
    assert L.prev_md((4, 15), date(2027, 1, 5)) == date(2026, 4, 15)


# ---------- Kilometer ----------
def test_log_km_one_entry_per_day_and_prunes():
    log = [{"d": "2020-01-01", "km": 10}]
    L.log_km(log, TODAY, 1000)
    L.log_km(log, TODAY, 1010)
    assert log == [{"d": "2026-12-17", "km": 1010}]


def test_avg_needs_span():
    log = [{"d": "2026-12-01", "km": 1000}, {"d": "2026-12-17", "km": 1200}]
    assert L.avg_km_per_day(log, TODAY) is None  # nur 16 Tage Verlauf
    assert L.avg_km_per_day(log, TODAY, est_year_km=18250) == pytest.approx(50)


def test_avg_from_log():
    log = [{"d": "2026-06-17", "km": 100000}, {"d": "2026-12-17", "km": 106000}]
    assert L.avg_km_per_day(log, TODAY) == pytest.approx(6000 / 183)


def test_avg_ignores_decreasing_odometer():
    log = [{"d": "2026-01-01", "km": 5000}, {"d": "2026-12-17", "km": 100}]
    assert L.avg_km_per_day(log, TODAY) is None


def test_km_at():
    log = [{"d": "2026-01-01", "km": 100}, {"d": "2026-06-01", "km": 500}]
    assert L.km_at(log, date(2026, 3, 1), 999) == 100
    assert L.km_at(log, date(2025, 1, 1), 999) == 999


# ---------- Fälligkeiten ----------
def ev(**kw):
    base = dict(due_date=None, due_km=None, odometer=100000, avg_per_day=None, today=TODAY, warn_days=30, warn_km=1000)
    base.update(kw)
    return L.evaluate(**base)


def test_unset():
    assert ev()["status"] == "unset"


def test_date_ok_soon_overdue():
    assert ev(due_date=date(2027, 6, 1))["status"] == "ok"
    soon = ev(due_date=date(2027, 1, 10))
    assert soon["status"] == "soon" and soon["days_left"] == 24
    over = ev(due_date=date(2026, 12, 12))
    assert over["status"] == "overdue" and over["days_left"] == -5


def test_due_today_is_soon_not_overdue():
    assert ev(due_date=TODAY)["status"] == "soon"


def test_km_thresholds():
    assert ev(due_km=105000)["status"] == "ok"
    assert ev(due_km=100800)["status"] == "soon"
    assert ev(due_km=100000)["status"] == "overdue"
    assert ev(due_km=99000)["km_left"] == -1000


def test_km_forecast_makes_it_soon():
    # 5000 km Rest, 200 km/Tag -> 25 Tage: bald, obwohl noch über der km-Grenze
    result = ev(due_km=105000, avg_per_day=200)
    assert result["status"] == "soon"
    assert result["forecast_days"] == 25 and result["basis"] == "km"


def test_earlier_of_date_and_km_wins():
    result = ev(due_date=date(2027, 12, 1), due_km=104000, avg_per_day=100)
    assert result["basis"] == "km" and result["eta_days"] == 40
    result = ev(due_date=date(2027, 1, 20), due_km=130000, avg_per_day=100)
    assert result["basis"] == "date" and result["eta_days"] == 34


def test_fraction_uses_interval():
    # TÜV alle 24 Monate, noch ~12 Monate -> etwa die Hälfte
    result = ev(due_date=date(2027, 12, 17), interval_months=24)
    assert 0.48 < result["fraction"] < 0.52
    assert ev(due_date=date(2026, 12, 1))["fraction"] == 0.0


# ---------- Reifen ----------
def test_expected_season():
    assert L.expected_season(date(2026, 12, 17), WINTER, SUMMER) == "winter"
    assert L.expected_season(date(2027, 2, 1), WINTER, SUMMER) == "winter"
    assert L.expected_season(date(2026, 4, 14), WINTER, SUMMER) == "winter"
    assert L.expected_season(date(2026, 4, 15), WINTER, SUMMER) == "summer"
    assert L.expected_season(date(2026, 10, 14), WINTER, SUMMER) == "summer"


def test_tires_ok_when_matching():
    result = L.tires_due("winter", TODAY, WINTER, SUMMER, 14)
    assert result["status"] == "ok" and result["due_date"] == "2027-04-15" and result["target"] == "summer"


def test_tires_overdue_when_wrong_season():
    result = L.tires_due("summer", TODAY, WINTER, SUMMER, 14)
    assert result["status"] == "overdue" and result["due_date"] == "2026-10-15" and result["target"] == "winter"
    assert result["days_left"] == -63


def test_tires_soon_before_swap():
    result = L.tires_due("summer", date(2026, 10, 5), WINTER, SUMMER, 14)
    assert result["status"] == "soon" and result["days_left"] == 10


def test_tires_swap_day_is_soon_then_overdue():
    assert L.tires_due("summer", date(2026, 10, 15), WINTER, SUMMER, 14)["status"] == "soon"
    assert L.tires_due("summer", date(2026, 10, 16), WINTER, SUMMER, 14)["status"] == "overdue"


def test_tires_unknown_current_defaults_to_summer():
    assert L.tires_due("", TODAY, WINTER, SUMMER, 14)["current"] == "summer"


# ---------- Versicherung ----------
def ins(**kw):
    base = {"enabled": True, "limit_km": 15000, "start_date": "2026-01-01", "start_km": 90000, "cancel_md": "11-30"}
    base.update(kw)
    return base


def test_insurance_change_due_and_ack():
    assert L.insurance_change_due(ins(), TODAY) == date(2027, 11, 30)
    assert L.insurance_change_due(ins(), date(2026, 11, 1)) == date(2026, 11, 30)
    # Dieses Jahr schon erledigt -> erst nächstes Jahr wieder
    assert L.insurance_change_due(ins(change_ack="2026-11-30"), date(2026, 11, 1)) == date(2027, 11, 30)


def test_insurance_mileage_ok():
    result = L.insurance_mileage(ins(), 96000, None, date(2026, 7, 1))
    assert result["used"] == 6000 and result["remaining"] == 9000
    assert result["status"] == "ok"  # Tempo ~ 11.800 km/Jahr


def test_insurance_mileage_projected_over_limit():
    result = L.insurance_mileage(ins(), 100000, None, date(2026, 7, 1))
    assert result["used"] == 10000 and result["status"] == "soon"
    assert result["projected"] > 15000 and result["exceed_date"]


def test_insurance_mileage_exceeded():
    result = L.insurance_mileage(ins(), 106000, None, date(2026, 12, 1))
    assert result["status"] == "overdue" and result["remaining"] == -1000


def test_insurance_mileage_uses_avg_early_in_year():
    result = L.insurance_mileage(ins(), 90500, 100, date(2026, 1, 10))  # nur 9 Tage -> Durchschnitt
    assert result["projected"] == 90500 - 90000 + 100 * (result["days_to_end"])


def test_insurance_mileage_unset_and_disabled():
    assert L.insurance_mileage(ins(enabled=False), 1, None, TODAY) is None
    assert L.insurance_mileage(ins(start_km=None), 1, None, TODAY)["status"] == "unset"


def test_roll_insurance_year():
    policy = ins(start_date="2025-03-01", start_km=80000)
    log = [{"d": "2026-02-27", "km": 91000}, {"d": "2026-03-05", "km": 91200}]
    assert L.roll_insurance_year(policy, log, 95000, TODAY) is True
    assert policy["start_date"] == "2026-03-01" and policy["start_km"] == 91000
    assert L.roll_insurance_year(policy, log, 95000, TODAY) is False


def test_tire_age_and_dot():
    result = L.tire_age(date(2021, 6, 30), 6, date(2026, 12, 10), 90)
    assert result["due_date"] == "2027-06-30" and result["age_months"] == 66
    assert result["status"] == "ok" and result["days_left"] == 202  # 90 Tage Vorwarnung: noch nicht "bald"
    assert L.tire_age(date(2021, 6, 30), 6, date(2027, 4, 15), 90)["status"] == "soon"
    assert L.tire_age(date(2021, 6, 30), 6, date(2027, 7, 1), 90)["status"] == "overdue"
    assert L.tire_age(date(2024, 1, 31), 6, date(2026, 12, 10), 90)["status"] == "ok"
    assert L.tire_age(date(2020, 2, 29), 6, date(2020, 3, 1), 90)["due_date"] == "2026-02-28"
    assert L.dot_to_month("2321") == date(2021, 6, 30)  # Woche 23 -> Juni 2021
    assert L.dot_to_month("0124") == date(2024, 1, 31)
    assert L.dot_to_month("5324") == date(2024, 12, 31)
    assert L.dot_to_month("5424") is None and L.dot_to_month("00 1") is None and L.dot_to_month("abcd") is None


# ---------- Kosten ----------
@pytest.mark.parametrize("value,expected", [
    ("249,90", 249.9), (12.345, 12.35), (0, 0.0), ("", None), (None, None), ("abc", None), (-1, None), (2_000_000, None), ("nan", None),
])
def test_parse_cost(value, expected):
    assert L.parse_cost(value) == expected


def test_cost_summary():
    entries = [
        {"date": "2026-12-01", "cost": 100.0},
        {"date": "2026-01-01", "cost": 50.5},
        {"date": "2026-01-17", "cost": 10.0},
        {"date": "2025-12-17", "cost": 20.0},   # genau 12 Monate her: nicht mehr in den letzten 12 Monaten
        {"date": "2025-12-18", "cost": 5.0},
        {"date": "2024-05-01", "cost": 1000.0},
        {"date": "2026-11-01", "cost": None},   # ohne Kosten
        {"date": "2027-03-01", "cost": 7.0},    # in der Zukunft: nur gesamt
    ]
    result = L.cost_summary(entries, TODAY)
    assert result == {"total": 1192.5, "year": 160.5, "last_12m": 165.5, "count": 8, "with_cost": 7}
    assert L.cost_summary([], TODAY) == {"total": 0, "year": 0, "last_12m": 0, "count": 0, "with_cost": 0}


def test_merge_cost_summaries():
    a = L.cost_summary([{"date": "2026-12-01", "cost": 100.0}], TODAY)
    b = L.cost_summary([{"date": "2025-01-01", "cost": 50.5}, {"date": "2026-11-01", "cost": None}], TODAY)
    assert L.merge_cost_summaries(a, b) == {"total": 150.5, "year": 100.0, "last_12m": 100.0, "count": 3, "with_cost": 2}
