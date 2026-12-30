"""Reclassify the committed snapshot offline. Scraper hints are not persisted."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from common import TYPE_LABELS, group_offers, is_pokemon_tcg, product_type, strip_accents  # noqa: E402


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
    excluded = {"https://www.pokemillon.com/products/super-prismatic?variant=55145905389891"}
    for o in offers:
        if o["url"] in excluded:
            continue
        title = o["title"]
        if not is_pokemon_tcg(title, True):
            continue
        kind = product_type(title, o["type"])
        if kind != o["type"]:
            changes[o["type"], kind] += 1
        buckets[kind, o["lang"]].append(dict(o, type=kind))
    after = group_offers([o for bucket in buckets.values() for o in bucket])
    kept = [o for g in after for o in g["offers"]]
    for g in after:
        assert len({o["gtin"] for o in g["offers"] if o.get("gtin")}) <= 1
        assert len({o["set"] for o in g["offers"] if o.get("set")}) <= 1
        assert len({o["url"] for o in g["offers"]}) == len(g["offers"])
    assert {o["url"] for o in kept} == {o["url"] for b in buckets.values() for o in b if o["price"] > 0}
    with capsys.disabled():
        print(f"RADAR {len(offers)} -> {len(kept)} offers, {len(groups)} -> {len(after)} groups, "
              f"{repeated_names(groups)} -> {repeated_names(after)} repeated names, {sum(changes.values())} changes {changes.most_common(15)}")
        for kind in TYPE_LABELS:
            before = [g for g in groups if g["type"] == kind]
            current = [g for g in after if g["type"] == kind]
            print("SECTION", kind, len(before), len(current), "repeated", repeated_names(current),
                  "offers", sum(len(g["offers"]) for g in current))
        for g in after:
            if g["lang"] == "es" and g["type"] == "upc" and g["best"] and g["set"] == "sv08.5":
                print("AUDIT", g["name"], g["best"], g["stores"], len(g["offers"]))
        keys = Counter((g["type"], g["lang"], g.get("set"), strip_accents(g["name"])) for g in after)
        for g in after:
            if keys[g["type"], g["lang"], g.get("set"), strip_accents(g["name"])] > 1:
                print("AUDIT repeated", g["name"], g["lang"], g["best"], [(o["title"], o["price"]) for o in g["offers"]][:3])
        # Report the actual published groups separately from the offline simulation.
        tagged = [o for o in offers if o.get("gtin")]
        print("GTIN", len(tagged), "offers from", len({o["store"] for o in tagged}), "stores")
        anniversary = [g for g in groups if g["lang"] == "es" and g["set"] == "30th" and g["best"]]
        print("LIVE30", len(anniversary), "listings")
        for g in anniversary:
            active = {o["store"] for o in g["offers"] if o["available"] and not o.get("viejo")}
            print("LIVE30", g["type"], g["best"], len(active), "active stores", g["name"])
        for g in after:
            if g.get("set") == "30th" and g["type"] in ("upc", "deck") and g["lang"] == "es":
                print("MODEL30", g["name"], g["best"], g["stores"])
        # Duplicates with different titles can evade repeated_names. Flag shared
        # product images for review without using photos alone to merge offers.
        images = defaultdict(set)
        for g in groups:
            if g["lang"] != "es" or not g["best"]:
                continue
            for o in g["offers"]:
                if o.get("available") and o.get("image") and not o.get("viejo"):
                    images[g["type"], g.get("set"), o["image"].split("?")[0]].add(g["name"])
                if "cartadia.com/products/coleccion-ultra-premium-celebracion-30-aniversario" in o["url"]:
                    print("CARTADIA", g["name"], o["url"], o["available"], o["price"])
        for kind in TYPE_LABELS:
            shared = [sorted(v) for (category, _, _), v in images.items() if category == kind and 1 < len(v) <= 5]
            print("SHARED", kind, len(shared), shared[:3])
        for stage, data in [("PUBLISHED", groups), ("SIMULATED", after)]:
            for g in data:
                if g["lang"] != "es" or not g["best"] or g["set"] not in ("me04", "me02", "30th"):
                    continue
                if g["type"] in ("blister", "booster_box", "bundle") or "2026" in g["name"]:
                    print(stage, g["set"], g["type"], g["name"], g["best"], g["stores"])
        # Check actual variant-level URLs after each feed refresh. A selector
        # can be unavailable, so an absent offer is not an ingestion failure.
        for g in groups:
            if g.get("set") != "me04" or g["lang"] != "es":
                continue
            for o in g["offers"]:
                if "factorycardstcg.com/products/pokemon-caos-creciente-espanol" in o["url"] or (
                    "supercollectors.es/producto/pokemon-caos-creciente-booster-box" in o["url"]
                ):
                    print("SELECTOR", g["type"], o["title"], o["price"], o["available"], o["url"])


def test_master_coverage(capsys):
    from maestro import build
    path = ROOT / "docs/data/precios.json"
    if not path.exists():
        pytest.skip("No generated snapshot in checkout")
    previous = json.loads(path.read_text())["grupos"]
    offers = [o for g in previous for o in g["offers"]]
    photo_path = path.with_name("fotos.json")
    photos = json.loads(photo_path.read_text()) if photo_path.exists() else {}
    groups, master = build(group_offers(offers, profiles=True), previous, photos, {}, {})
    assert len(master["products"]) == len(groups)
    assert {o["url"] for g in groups for o in g["offers"]} == {o["url"] for o in offers if o["price"] > 0}
    assert all(len({o["lang"] for o in g["offers"]}) == 1 for g in groups)
    with capsys.disabled():
        print("MASTER", len(groups), len(master["signatures"]), len(master["review"]),
              Counter(g["confidence"] for g in groups))
        # Show shortlisted offers, including conflicts with apparently identical photos.
        master_path = path.with_name("maestro.json")
        if master_path.exists():
            published = json.loads(master_path.read_text())
            keys = {p.get(k) for p in published["review"][:24] for k in ("key", "b") if p["distance"] <= 2}
            for g in previous:
                if g["key"] in keys or any(o.get("priceReview") for o in g["offers"]):
                    print("PHOTO", g["key"], g["best"], [(o["price"], o["url"]) for o in g["offers"]
                                                       if o["available"]][:6])
