"""Offline diagnostic on a checkout containing the generated price snapshot."""
from collections import Counter
import json
from pathlib import Path
import re
import sys
import warnings

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from common import is_pokemon_tcg, product_type, strip_accents  # noqa: E402


def test_catalog_snapshot():
    path = ROOT / "docs/data/precios.json"
    if not path.exists():
        return
    groups = json.loads(path.read_text())["grupos"]
    offers = [o for g in groups for o in g["offers"]]
    urls = Counter(o["url"] for o in offers)
    items = Counter((g["type"], g["lang"], g.get("set"), strip_accents(g["name"])) for g in groups)
    counts, examples = Counter(), {}
    for o in offers:
        title = o["title"]
        t = strip_accents(title)
        if not is_pokemon_tcg(title, True):
            issue = "excluded"
        elif o["type"] == "pack" and re.search(r"promo|mystery|misteri|[2-9] ?x|\d+ (?:boosters|packs|sobres)|lote|abiert|opened|\bset of", t):
            issue = "pack?"
        elif o["type"] == "booster_box" and re.search(r"tin\b|lata|blister|bundle|mazo", t):
            issue = "box?"
        elif o["type"] == "other" and re.search(r"pack|sobres|latas|tins", t):
            issue = "other?"
        elif urls[o["url"]] > 1:
            issue = "url"
        else:
            continue
        counts[issue] += 1
        examples.setdefault(issue, [])
        if len(examples[issue]) < 8 and title not in examples[issue]:
            examples[issue].append(title[:90])
    repeats = [k[-1] for k, n in items.items() if n > 1]
    warnings.warn(f"RADAR {len(groups)} groups, {len(offers)} offers, {len(offers)-len(urls)} duplicate URLs, "
                  f"{len(repeats)} repeated names {repeats[:6]}, {counts}, {examples}", stacklevel=1)
    assert len({g["key"] for g in groups}) == len(groups)
