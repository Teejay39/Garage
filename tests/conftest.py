"""Lädt logic.py und const.py ohne Home Assistant (die Rechenlogik braucht keins)."""
import importlib.util
import sys
import types
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "garage"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"garage_pure.{name}", PKG_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[f"garage_pure.{name}"] = module
    spec.loader.exec_module(module)
    return module


if "garage_pure" not in sys.modules:
    package = types.ModuleType("garage_pure")
    package.__path__ = [str(PKG_DIR)]
    sys.modules["garage_pure"] = package
    _load("const")
    _load("logic")
    _load("fuel")
    _load("export")
    _load("receipt")


pytest_plugins = ["pytest_homeassistant_custom_component"] if importlib.util.find_spec("pytest_homeassistant_custom_component") else []
