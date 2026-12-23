"""Die Karten-Texte: beide Sprachen haben dieselben Schlüssel, und jeder im Code benutzte Schlüssel ist übersetzt."""
import json
import re
from pathlib import Path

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
