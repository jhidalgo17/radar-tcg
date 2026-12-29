"""Offline regression tests for the maximum price on personal restock alerts."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from alertas import due, parse_alert


def subscription(limit, mode="Bajada de precio y reposición dentro del límite"):
    body = f"### Clave del producto\nitem\n### Precio máximo (€)\n{limit}\n### Avisar de\n{mode}"
    return parse_alert({"number": 123, "body": body})


def test_restock_respects_maximum_and_includes_exact_price():
    alert = subscription("5,49 €")
    state = {"disponible": False}
    assert due(alert, {"name": "Sobre", "best": 5.50}, state) is None
    assert due(alert, {"name": "Sobre", "best": 5.49}, state)
    assert due(alert, {"name": "Sobre", "best": 5.10}, state)


def test_restock_without_limit_still_requires_a_stock_transition():
    alert = subscription("_No response_", "Solo reposición")
    group = {"name": "Caja", "best": 80}
    assert due(alert, group, {"disponible": False})
    assert due(alert, group, {"disponible": True}) is None
    assert due(alert, {"name": "Caja", "best": None}, {"disponible": False}) is None


def test_price_drop_after_expensive_restock():
    alert = subscription("5,49")
    group = {"name": "Sobre", "best": 5.49}
    assert due(alert, group, {"disponible": True})
    assert due(alert, group, {"disponible": True, "precio": 5.49}) is None
