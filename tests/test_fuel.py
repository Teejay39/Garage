import pytest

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


# ---------- Belege ----------
PACE = """Deine Tankung bei
OIL!
Meißner Straße 246
Datum 16.12.2026, 17:54
Super 50,14 EUR
Zapfsäule 5
· Menge 27,87 L
· Preis / L 1,799 EUR
Gesamt 50,14 EUR
Netto 42,13 EUR
MwSt. 19% A 8,01 EUR
Zahlmethode PACE Pay
"""

# So liest die Texterkennung den Tankstar-Beleg (ein reines Bild): Zeilen in Lesereihenfolge, mit Erkennungsfehlern
TANKSTAR_OCR = """star Tankstelle
09557F1oha
28,05 Liter
SAULENNUMMER
*Diesel
57,75 EUR*
2,059 EUR/Liter
Betrag:
57.75 EUR
TOTAL
57,75 EUR
MWST 19,00% A 9,22 EUR
NETTO 48,53 EUR BRUTTO 57,75 EUR
16.12.26 06:21 KEIN BEDIENE K.0004
"""


def test_parse_pace_receipt():
    assert F.parse_receipt_text(PACE) == {"date": "2026-12-16", "liters": 27.87, "price": 50.14}


def test_parse_tankstar_ocr_receipt():
    assert F.parse_receipt_text(TANKSTAR_OCR) == {"date": "2026-12-16", "liters": 28.05, "price": 57.75}


def test_parse_receipt_ignores_nonsense():
    assert F.parse_receipt_text("Hallo Welt") == {}
    assert F.parse_receipt_text("Datum 31.02.2026 Menge 0,5 L Gesamt 0,50 EUR") == {}


def test_receipt_date_from_name():
    assert F.receipt_date_from_name("digitaler_tankstar_Beleg_Flha_Chemnitzer_14b_16_12_2026_06.21.36.pdf") == "2026-12-16"
    assert F.receipt_date_from_name("20261216_receipt_791e11.pdf") == "2026-12-16"
    assert F.receipt_date_from_name("beleg.pdf") is None


def test_read_receipt_image_only_falls_back_to_filename_date():
    import io

    from garage_pure import receipt as R
    from pypdf import PdfWriter

    out = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(out)
    result = R.read_receipt(out.getvalue(), "Beleg_16_12_2026_06.21.36.pdf")
    assert result["date"] == "2026-12-16" and result["image_only"] is True and "liters" not in result
    with pytest.raises(ValueError):
        R.read_receipt(b"kein pdf", "x.pdf")


def test_fuel_csv_german_and_english():
    from garage_pure import export as X

    log = [stop(1, "2026-11-01", 1000, 40, 70), {**stop(2, "2026-11-20", 1600, 36, 54), "note": "=SUM(A1)"}]
    de = X.fuel_csv(log, german=True).lstrip(X.BOM).split("\r\n")
    assert de[0].startswith("Datum;Kilometerstand;Liter")
    assert de[1] == "2026-11-01;1000;40;70;1,75;ja;;"
    assert de[2] == "2026-11-20;1600;36;54;1,5;ja;6;'=SUM(A1)"  # 36 l auf 600 km, Formel entschärft
    en = X.fuel_csv(log).split("\r\n")
    assert en[0].startswith("\ufeffDate,Odometer,Liters") and en[2].startswith("2026-11-20,1600,36,54,1.5,yes,6,")


def test_history_csv_labels_and_order():
    from garage_pure import export as X

    entries = [
        {"date": "2026-05-01", "at": "b", "item": "tuv", "name": "tuv", "km": 90000, "cost": 120.5, "note": ""},
        {"date": "2026-02-01", "at": "a", "item": "manual", "name": "Batterie", "km": None, "cost": None, "note": "mit, Komma"},
    ]
    rows = X.history_csv(entries, german=True).lstrip(X.BOM).split("\r\n")
    assert rows[1] == "2026-02-01;Batterie;;;mit, Komma"
    assert rows[2] == "2026-05-01;TÜV;90000;120,5;"


def _w(log, **new):
    entry = {"id": "new", "date": "2026-12-01", "km": 3000, "liters": 40, "price": 70, "full": True, "note": "", **new}
    return F.fuel_warnings(log, entry)


def test_warnings_quiet_for_normal_stop():
    log = [stop(1, "2026-11-01", 1000, 40, 70), stop(2, "2026-11-15", 1700, 42, 73)]  # ca. 6 l/100 km
    assert _w(log, km=2400, liters=42, price=73) == []
    assert _w([]) == []  # erstes Tanken überhaupt


def test_warnings_odometer():
    log = [stop(1, "2026-11-01", 1000, 40, 70), stop(2, "2026-11-15", 1700, 42, 73)]
    assert "km_lower" in _w(log, km=1500)
    assert "km_jump" in _w(log, km=6000, liters=40)


def test_warnings_consumption_and_price():
    log = [stop(1, "2026-11-01", 1000, 40, 70), stop(2, "2026-11-15", 1700, 42, 73)]
    assert "l100_high" in _w(log, km=2000, liters=60)  # 20 l/100 km
    assert "l100_low" in _w(log, km=2500, liters=10)  # 1,25 l/100 km
    assert "price_odd" in _w(log, km=2400, liters=42, price=7.3)  # 0,17 pro Liter
    assert "price_odd" in _w(log, km=2400, liters=42, price=130)  # 3,10 pro Liter, +80 %
    assert _w(log, km=2400, liters=42, price=None) == []


def test_warnings_ignore_own_old_version_when_editing():
    log = [stop(1, "2026-11-01", 1000, 40, 70), stop(2, "2026-11-15", 1700, 42, 73)]
    assert _w(log, id="f2", date="2026-11-15", km=1700, liters=42, price=73) == []


def test_half_empty_tank_does_not_skew_consumption():
    """Von voll zu voll: Egal wie leer der Tank war, es zählt nur, was seit dem letzten Volltanken verbraucht wurde."""
    log = [
        stop(1, "2026-11-01", 1000, 40),
        stop(2, "2026-11-10", 1500, 30),  # Tank war halb leer: 30 l auf 500 km = 6 l/100 km
        stop(3, "2026-11-20", 2000, 30),  # fast leer getankt, gleicher Verbrauch
    ]
    assert F.fuel_stats(log)["per_entry"] == {"f2": 6.0, "f3": 6.0}


def test_missed_stop_leaves_that_stretch_out():
    log = [
        stop(1, "2026-11-01", 1000, 40),
        stop(2, "2026-11-10", 1500, 30),  # 6,0
        {**stop(3, "2026-11-20", 2500, 30), "missed": True},  # 1000 km, aber ein Stopp fehlt davor
        stop(4, "2026-11-30", 3000, 30),  # 6,0
    ]
    stats = F.fuel_stats(log)
    assert stats["per_entry"] == {"f2": 6.0, "f4": 6.0}
    assert stats["avg_l_100km"] == 6.0 and stats["km_tracked"] == 1000
    assert F.fuel_entry({"date": "2026-12-01", "km": 1, "liters": 1, "missed": True})["missed"] is True
    assert F.fuel_entry({"date": "2026-12-01", "km": 1, "liters": 1})["missed"] is False


def test_missed_partial_fill_waits_for_next_full_tank():
    log = [
        stop(1, "2026-11-01", 1000, 40),
        {**stop(2, "2026-11-10", 1500, 10, full=False), "missed": True},
        stop(3, "2026-11-20", 2000, 30),  # Basis fehlt: noch nichts rechenbar
        stop(4, "2026-11-30", 2500, 30),
    ]
    assert F.fuel_stats(log)["per_entry"] == {"f4": 6.0}


def test_tank_size_range_rest_and_warning():
    log = [stop(1, "2026-11-01", 1000, 40), stop(2, "2026-11-10", 1500, 30), stop(3, "2026-11-20", 2000, 30, full=False)]
    view = F.fuel_view(True, log, tank=50)
    assert view["tank_liters"] == 50 and view["range_km"] == 830  # 50 l / 6 l/100 km = 833 km, auf 10 km gerundet
    rest = {e["id"]: e["rest_l"] for e in view["recent"]}
    assert rest == {"f1": 10.0, "f2": 20.0, "f3": None}  # Teilbetankung: keine Restmenge
    assert "over_tank" not in F.fuel_warnings(log, stop(4, "2026-11-30", 2500, 52))  # 4 % drüber ist Toleranz
    assert "over_tank" in F.fuel_warnings(log, stop(4, "2026-11-30", 2500, 60), 50)
    assert "over_tank" not in F.fuel_warnings(log, stop(4, "2026-11-30", 2500, 60))  # ohne Tankvolumen nie


def test_without_tank_size_nothing_changes():
    view = F.fuel_view(True, [stop(1, "2026-11-01", 1000, 40), stop(2, "2026-11-10", 1500, 30)])
    assert view["tank_liters"] is None and view["range_km"] is None and view["recent"][0]["rest_l"] is None
    assert F.tank_liters("") is None and F.tank_liters(0) is None and F.tank_liters("55,5") is None
