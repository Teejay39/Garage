"""Die Karten-Texte: beide Sprachen haben dieselben Schlüssel, und jeder im Code benutzte Schlüssel ist übersetzt."""
import json
import re
from pathlib import Path
from string import Formatter

import pytest

from custom_components.garage.const import CARD_DESIGNS
from custom_components.garage.i18n import ITEM_NAMES, RECEIPT_TEXTS, SEASONS, TEXTS, build_notification

FRONTEND = Path(__file__).parents[1] / "custom_components" / "garage" / "frontend"


def _load(lang):
    return json.loads((FRONTEND / "translations" / f"{lang}.json").read_text(encoding="utf-8"))


def test_languages_have_the_same_keys():
    assert set(_load("de")) == set(_load("en"))


def test_keys_used_by_the_card_exist():
    js = (FRONTEND / "garage-card.js").read_text(encoding="utf-8")
    used = set(re.findall(r'_t\("([a-z0-9_]+)"', js))
    for lang in ("de", "en"):
        missing = used - set(_load(lang))
        assert not missing, f"{lang}: {sorted(missing)}"


def test_insurance_change_says_switch_by():
    assert _load("de")["target_change"].startswith("Wechseln bis")
    assert _load("en")["target_change"].startswith("Switch by")


def _keys_built_by_the_card():
    """Schlüssel, die die Karte aus einer Auswahl zusammensetzt."""
    seasons = [f"season_{s}" for s in ("winter", "summer", "allseason")]
    kinds = [f"kind_{k}" for k in ITEM_NAMES["en"] if k not in ("tire_age",)]  # Reifensätze tragen ihren eigenen Namen
    return seasons + kinds + [f"opt_design_{d}" for d in ("auto", *CARD_DESIGNS)] + ["update_available", "update_reload"]


@pytest.mark.parametrize("lang", ["de", "en"])
def test_every_option_has_a_text_in_the_card(lang):
    texts = _load(lang)
    assert not [key for key in _keys_built_by_the_card() if not texts.get(key)]


@pytest.mark.parametrize("texts", [TEXTS, RECEIPT_TEXTS, ITEM_NAMES, SEASONS])
def test_notification_texts_match_in_all_languages(texts):
    """Gleiche Schlüssel und gleiche Platzhalter, sonst scheitert die Meldung in einer Sprache."""
    def fields(text):
        return {name for _, name, _, _ in Formatter().parse(text) if name}

    assert set(texts["de"]) == set(texts["en"])
    assert {k: fields(v) for k, v in texts["de"].items()} == {k: fields(v) for k, v in texts["en"].items()}


def _due(**extra):
    base = {"days_left": None, "km_left": None, "forecast_days": None, "due_date": None}
    return {**base, **extra}


SOON = [
    _due(days_left=5, due_date="2026-12-31"),
    _due(days_left=0, due_date="2026-12-26"),
    _due(km_left=500),
    _due(km_left=500, forecast_days=12, days_left=5, due_date="2026-12-31"),
]
OVERDUE = [_due(days_left=-3, due_date="2026-12-23"), _due(km_left=-20), _due(km_left=0, days_left=-3, due_date="2026-12-23")]


def _notifications():
    """Jede Art von Eintrag, jeder Zustand und jede wählbare Reifenart."""
    for kind, cases in (("soon", SOON), ("overdue", OVERDUE)):
        for case in cases:
            for item in ("tuv", "service", "custom"):
                yield kind, {"kind": item, "name": "Vignette", **case}
            if case["days_left"] is None:
                continue
            yield kind, {"kind": "ins_change", **case}
            yield kind, {"kind": "tire_age", "name": "Satz 1", "made": "2020-12-01", "max_age": 6, **case}
            for target in ("winter", "summer"):
                for summer_type in ("summer", "allseason"):
                    yield kind, {"kind": "tires", "target": target, "summer_type": summer_type, **case}
        for projected, exceed in ((None, None), (16000, "2027-02-01")):
            yield kind, {"kind": "ins_km", "used": 14000, "limit": 15000, "projected": projected, "exceed_date": exceed}
    for start_km in (None, 12000):
        yield "soon", {"kind": "ins_start", "start_date": "2027-01-01", "start_km": start_km}


@pytest.mark.parametrize("lang", ["de", "en"])
def test_every_kind_of_notification_can_be_built(lang):
    seen = set()
    for kind, item in _notifications():
        title, text = build_notification(lang, "Passat", item, kind)
        assert title and text, item
        assert not re.search(r"[{}]|\b(in|for|by) -\d|None", title + text), f"{title} / {text}"
        seen.add(item["kind"])
    assert seen == {*ITEM_NAMES[lang], "custom"}


def test_card_never_reloads_by_itself():
    """Neu geladen wird nur über den Knopf im Hinweis „Neue Version verfügbar“."""
    js = (FRONTEND / "garage-card.js").read_text(encoding="utf-8")
    assert re.findall(r".*location\.reload\(.*", js) == [
        '  const button = h("button", { type: "button", onclick: () => location.reload() });'
    ]
