"""Pickup is opt-in. Test known records without looking up addresses online."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from tiendas import apply_extras


def test_pickup_by_location():
    rows = json.loads((ROOT / "scripts/tiendas_extra.json").read_text(encoding="utf-8"))
    stores = apply_extras({}, [s for s in rows if s["nombre"].startswith("Nunca Es Demasiado")],
                          locate=lambda address: (41.39, 2.17))
    assert len(stores) == 2
    assert [s["nombre"] for s in stores.values() if s.get("recogida")] == ["Nunca Es Demasiado TCG Hospitalet"]


def test_hospitalet_survives_missing_geocoder():
    rows = json.loads((ROOT / "scripts/tiendas_extra.json").read_text(encoding="utf-8"))
    stores = apply_extras({}, [s for s in rows if s["nombre"] == "Nunca Es Demasiado TCG Hospitalet"],
                          locate=lambda address: None)
    assert len(stores) == 1
    store = next(iter(stores.values()))
    assert store["recogida"] and (store["lat"], store["lon"]) == (41.3393335, 2.1075133)
