from garage_pure import fuel as F  # noqa: E402  (conftest legt das Paket an)


def stop(i, day, km, liters, price=None, full=True):
    return {"id": f"f{i}", "date": day, "km": km, "liters": liters, "price": price, "full": full, "note": ""}


def test_fuel_entry_validates_and_rounds():
    entry = F.fuel_entry({"date": "2026-12-01", "km": "1000.4", "liters": "42.456", "price": "74.3"})
    assert entry["km"] == 1000 and entry["liters"] == 42.46 and entry["price"] == 74.3 and entry["full"] is True
    assert F.fuel_entry({"date": "2026-12-01", "km": 1000, "liters": 0}) is None
    assert F.fuel_entry({"date": "kaputt", "km": 1000, "liters": 10}) is None
    assert F.fuel_entry({"date": "2026-12-01", "liters": 10}) is None
    assert F.fuel_entry({"date": "2026-12-01", "km": 1, "liters": 1, "price": ""})["price"] is None
    assert F.fuel_entry({"date": "2026-12-01", "km": 1, "liters": 1, "full": False})["full"] is False


def test_no_consumption_before_second_full_tank():
    stats = F.fuel_stats([stop(1, "2026-11-01", 1000, 40, 70)])
    assert stats["avg_l_100km"] is None and stats["last_l_100km"] is None and stats["cost_100km"] is None
    assert stats["count"] == 1 and stats["total_cost"] == 70


def test_full_to_full_with_partial_fill_in_between():
    log = [
        stop(1, "2026-11-01", 1000, 40, 70),
        stop(2, "2026-11-10", 1300, 10, 18, full=False),
        stop(3, "2026-11-20", 1600, 26, 46),  # 36 l auf 600 km = 6 l/100 km
        stop(4, "2026-12-01", 2100, 35, 63),  # 35 l auf 500 km = 7 l/100 km
    ]
    stats = F.fuel_stats(log)
    assert stats["per_entry"] == {"f3": 6.0, "f4": 7.0}
    assert stats["last_l_100km"] == 7.0
    assert stats["avg_l_100km"] == round(71 / 1100 * 100, 2)  # gewichtet nach Strecke
    assert stats["cost_100km"] == round((18 + 46 + 63) / 1100 * 100, 2)
    assert stats["km_tracked"] == 1100
    assert stats["last_price_l"] == round(63 / 35, 3)


def test_unsorted_input_and_missing_price_only_skips_cost():
    log = [
        stop(3, "2026-12-01", 1500, 30, None),
        stop(1, "2026-11-01", 1000, 40, 70),
    ]
    stats = F.fuel_stats(log)
    assert stats["avg_l_100km"] == 6.0
    assert stats["cost_100km"] is None


def test_partial_fills_before_first_full_tank_are_ignored():
    log = [stop(1, "2026-10-01", 500, 20, full=False), stop(2, "2026-11-01", 1000, 40), stop(3, "2026-12-01", 1500, 30)]
    assert F.fuel_stats(log)["avg_l_100km"] == 6.0


def test_same_or_lower_odometer_is_skipped():
    log = [stop(1, "2026-11-01", 1000, 40), stop(2, "2026-11-02", 1000, 5), stop(3, "2026-12-01", 1500, 30)]
    stats = F.fuel_stats(log)
    assert stats["per_entry"] == {"f3": 6.0}  # die 5 l zählen zum nächsten Intervall nicht mit


def test_fuel_view_lists_newest_first_with_per_liter_price():
    log = [stop(i, f"2026-11-{i:02d}", 1000 + i * 100, 10, 17.5) for i in range(1, 9)]
    view = F.fuel_view(True, log)
    assert view["enabled"] is True and view["count"] == 8
    assert [e["id"] for e in view["recent"]] == ["f8", "f7", "f6", "f5", "f4"]
    assert view["recent"][0]["price_l"] == 1.75 and view["recent"][0]["l_100km"] == 10.0
    assert "per_entry" not in view


def test_clean_log_drops_bad_entries_and_caps():
    raw = [stop(i, "2026-01-01", i, 1) for i in range(F.FUEL_MAX + 5)] + [{"date": "x"}, "nope"]
    log = F.clean_log(raw)
    assert len(log) == F.FUEL_MAX and log[-1]["km"] == F.FUEL_MAX + 4
