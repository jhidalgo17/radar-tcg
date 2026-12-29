"""Reclassify the committed snapshot offline. Scraper hints are not persisted."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
import warnings

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from common import group_offers, is_pokemon_tcg, product_type, strip_accents  # noqa: E402


def repeated_names(groups):
    counts = Counter((g["type"], g["lang"], g.get("set"), strip_accents(g["name"])) for g in groups)
    return sum(n > 1 for n in counts.values())


def test_catalog_snapshot():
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
        kind = product_type(title)
        if kind == "other" and o["type"] != "other":
            # Keep metadata-only formats unless the title explicitly rules out a normal pack.
            from common import variants
            if not variants(title) & {"promo", "mystery"}:
                kind = o["type"]
        if kind != o["type"]:
            changes[o["type"], kind] += 1
        buckets[kind, o["lang"]].append(dict(o, type=kind))
    after = [g for bucket in buckets.values() for g in group_offers(bucket)]
    kept = [o for g in after for o in g["offers"]]
    for g in after:
        assert len({o["set"] for o in g["offers"] if o.get("set")}) <= 1
        assert len({o["url"] for o in g["offers"]}) == len(g["offers"])
    assert {o["url"] for o in kept} == {o["url"] for b in buckets.values() for o in b if o["price"] > 0}
    warnings.warn(f"RADAR {len(offers)} -> {len(kept)} offers, {len(groups)} -> {len(after)} groups, "
                  f"{repeated_names(groups)} -> {repeated_names(after)} repeated names, {changes.most_common(15)}", stacklevel=1)
