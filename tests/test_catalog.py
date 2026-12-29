"""Reclassify the committed snapshot offline. Scraper hints are not persisted."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from common import group_offers, is_pokemon_tcg, product_type, strip_accents  # noqa: E402


def repeated_names(groups):
    counts = Counter((g["type"], g["lang"], g.get("set"), strip_accents(g["name"])) for g in groups)
    return sum(n > 1 for n in counts.values())


def test_catalog_snapshot(capsys):
    path = ROOT / "docs/data/precios.json"
    if not path.exists():
        pytest.skip("No generated snapshot in checkout")
    groups = json.loads(path.read_text())["grupos"]
    offers = [o for g in groups for o in g["offers"]]
    buckets = defaultdict(list)
    changes = Counter()
    for o in offers:
        title = o["title"]
        if not is_pokemon_tcg(title, True):
            continue
        kind = product_type(title, o["type"])
        if kind != o["type"]:
            changes[o["type"], kind] += 1
        buckets[kind, o["lang"]].append(dict(o, type=kind))
    after = [g for bucket in buckets.values() for g in group_offers(bucket)]
    kept = [o for g in after for o in g["offers"]]
    for g in after:
        assert len({o["set"] for o in g["offers"] if o.get("set")}) <= 1
        assert len({o["url"] for o in g["offers"]}) == len(g["offers"])
    assert {o["url"] for o in kept} == {o["url"] for b in buckets.values() for o in b if o["price"] > 0}
    with capsys.disabled():
        print(f"RADAR {len(offers)} -> {len(kept)} offers, {len(groups)} -> {len(after)} groups, "
              f"{repeated_names(groups)} -> {repeated_names(after)} repeated names, {sum(changes.values())} changes {changes.most_common(15)}")
        for g in groups:
            if g["lang"] == "es" and g["type"] == "upc" and g["best"]:
                print("AUDIT", g.get("set"), g["key"], [(o["title"], o["price"], o["url"]) for o in g["offers"] if o["available"]][:5])
        for o in offers:
            if o["store"] == "pokemillon" and o["type"] in ("upc", "etb", "booster_box") and o["price"] < 30:
                print("CHECK",o["title"],o["price"],o["url"])
