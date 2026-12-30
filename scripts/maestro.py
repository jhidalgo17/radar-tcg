"""Canonical catalogue, identity continuity and explainable visual evidence."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import re
from statistics import median

from common import plain, stable_keys, tokens, similarity
from visual import distance, photo_id


def signature(g):
    p = g["_profile"]
    # Names can change without changing an established family or a verified EAN.
    identity = p["family"] or p["gtin"] or plain(g["name"]).strip()
    parts = [g["set"], g["lang"], g["type"], p["count"], p["flags"], identity]
    return sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:24]


def photo_records(g, cache):
    return [cache[k] for k in dict.fromkeys(photo_id(o["image"]) for o in g["offers"] if o.get("image"))
            if cache.get(k, {}).get("h")][:5]


def compatible(a, b, dist):
    x, y = a["_profile"], b["_profile"]
    if not a["set"] or a["lang"] == "?" or any(a[k] != b[k] for k in ("set", "type", "lang")):
        return False
    if x["forced"] or y["forced"] or any(x[k] != y[k] for k in ("flags", "family", "count", "pokemon")):
        return False
    if x["gtin"] and y["gtin"] and x["gtin"] != y["gtin"]:
        return False
    if {o["store"] for o in a["offers"]} & {o["store"] for o in b["offers"]}:
        return False
    if not a["best"] or not b["best"]:
        return False
    # Reviewed PokeBank SKU. The public price differs from the members-only
    # banner. Both offers must show exactly the same artwork and format.
    if (dist == 0 and a["set"] == "me05" and a["lang"] == "es" and a["type"] == "blister"
            and x["family"] == ["standard", 3, []] and "00196214142442" in (x["gtin"], y["gtin"])):
        return True
    if not .72 <= a["best"] / b["best"] <= 1/.72:
        return False
    if any(re.search(r"\b(?:aleatorio|random|confirmar|lote|case|surtido|display|assorted)\b", plain(g["name"]))
           for g in (a, b)):
        return False
    # A generic listing with no model or quantity must never absorb a variant.
    return bool(x["gtin"] and x["gtin"] == y["gtin"] or
                x["pokemon"] and x["count"] and a["type"] in ("blister", "tin", "collection", "upc"))


def evidence(a, b, photos):
    left, right = photos[id(a)], photos[id(b)]
    return min((distance(x, y) for x in left for y in right), default=64)


def match_photos(groups, cache):
    buckets = defaultdict(list)
    photos, pairs, out = {}, [], []
    for g in sorted(groups, key=lambda g: -g["stores"]):
        photos[id(g)] = photo_records(g, cache)
        if not photos[id(g)] or not g["set"] or g["lang"] == "?" or not g["best"]:
            out.append(g)
            continue
        bucket = buckets[g["lang"], g["set"], g["type"]]
        for other in bucket:
            dist = evidence(g, other, photos)
            if dist > 6:
                continue
            can_join = compatible(g, other, dist)
            a, b = tokens(g["name"]), tokens(other["name"])
            # Ignore a few marketing words, but never variant numbers or letters.
            def distinctive(name):
                return set(plain(name).split()) - {"jcc", "tcg", "pokemon", "de", "the", "espanol", "es",
                                                   "ingles", "english", "en", "promo", "con", "carta", "cartas",
                                                   "sobres", "sobre", "pack", "packs", "booster", "blister"}
            left, right = distinctive(g["name"]), distinctive(other["name"])
            labels = [{v for r in photos[id(item)] for v in r.get("ocr", [])} for item in (g, other)]
            agree = not all(labels) or labels[0] == labels[1]
            join = (dist <= 3 and can_join and agree and left == right and
                    (similarity(a, b) >= .5 or bool(labels[0] & labels[1])))
            pairs.append((g, other, dist, join))
            if join:
                other["offers"].extend(g["offers"])
                other["offers"].sort(key=lambda o: (not o["available"], bool(o.get("viejo")), o["price"]))
                other["best"] = min(other["best"], g["best"])
                other["stores"] = len({o["store"] for o in other["offers"]})
                other["_profile"]["gtin"] = other["_profile"]["gtin"] or g["_profile"]["gtin"]
                other["visualMatch"] = True
                break
        else:
            bucket.append(g)
            out.append(g)
    return out, pairs


def reference_key(g):
    """The text matcher can split an outlier into its own group before scoring."""
    p = g["_profile"]
    if not g["set"] or g["lang"] == "?" or p["forced"] or p["flags"]:
        return None
    if not p["family"] and g["type"] not in ("etb", "booster_box", "pack", "bundle"):
        return None
    return (g["lang"], g["type"], g["set"], p["count"], tuple(p["pokemon"]), json.dumps(p["family"]))


def evaluate(g, cache, related):
    shops = {}
    for o in g["offers"]:
        o.pop("priceReview", None)
        if o["available"] and not o.get("viejo"):
            shops.setdefault(o["store"], []).append(o["price"])
    p = g["_profile"]
    certain = bool(g["set"] and g["lang"] != "?" and "confirmar" not in g["name"].lower())
    reasons = []
    if not certain:
        reasons.append("datos incompletos")
    if p["gtin"]:
        reasons.append("GTIN")
    if p["family"]:
        reasons.append("familia identificada")
    if g.get("visualMatch"):
        reasons.append("coincidencia visual")
    reference = related.get(reference_key(g), shops)
    checked = 0
    for o in g["offers"]:
        if o.get("image") and cache.get(photo_id(o["image"]), {}).get("h"):
            checked += 1
        others = [min(values) for s, values in reference.items() if s != o["store"]]
        if len(others) >= 3 and o["available"] and not o.get("viejo"):
            ref = median(others)
            if o["price"] < ref * .30 or o["price"] > ref * 4:
                o["priceReview"] = True
    if any(o.get("priceReview") for o in g["offers"]):
        reasons.append("precio atípico")
    eligible = [o for o in g["offers"] if o["available"] and not o.get("priceReview")]
    fresh = [o for o in eligible if not o.get("viejo")]
    g["best"] = min((o["price"] for o in fresh or eligible), default=None)
    g["confidence"] = ("baja" if not certain else "alta" if p["gtin"] or g.get("visualMatch") or
                       (p["family"] and len(shops) >= 2) else "media")
    if checked:
        g["photosChecked"] = checked
    return reasons


def build(groups, previous, cache, registry, overrides):
    groups, pairs = match_photos(groups, cache)
    # Existing URLs retain priority. A unique master identity can reclaim a key
    # when every URL has changed, but cannot take another live product's key.
    counts = Counter(signature(g) for g in groups)
    old = {o["url"]: g["key"] for g in previous for o in g["offers"]}
    occupied = {old[o["url"]] for g in groups for o in g["offers"] if o["url"] in old}
    claims = list(previous)
    for g in groups:
        sig = signature(g)
        key = registry.get(sig)
        if (counts[sig] == 1 and key and key not in occupied and not g["_profile"]["forced"]
                and not any(o["url"] in old for o in g["offers"])):
            claims.append({"key": key, "offers": g["offers"]})
            occupied.add(key)
    stable_keys(groups, claims, forced=set(overrides.values()))
    related = defaultdict(lambda: defaultdict(list))
    for g in groups:
        key = reference_key(g)
        if key is not None:
            for o in g["offers"]:
                if o["available"] and not o.get("viejo"):
                    related[key][o["store"]].append(o["price"])
    # Preserve old alert links only for an unambiguous many-to-one merge.
    targets = defaultdict(set)
    live_keys = {g["key"] for g in groups}
    for g in groups:
        for o in g["offers"]:
            if o["url"] in old:
                targets[old[o["url"]]].add(g["key"])
    aliases = defaultdict(set)
    for old_group in previous:
        target = targets[old_group["key"]]
        if len(target) == 1:
            aliases[next(iter(target))].update({old_group["key"], *old_group.get("aliases", [])} - live_keys)
    catalogue = {}
    # A missing retailer must not erase the identity of a temporarily absent SKU.
    signatures = {sig: key for sig, key in registry.items() if key not in live_keys and sig not in counts}
    for g in groups:
        sig = signature(g)
        if counts[sig] == 1:
            signatures[sig] = g["key"]
        if aliases[g["key"]]:
            g["aliases"] = sorted(aliases[g["key"]])
        reasons = evaluate(g, cache, related)
        p = g.pop("_profile")
        catalogue[g["key"]] = {"name": g["name"], "set": g["set"], "type": g["type"], "lang": g["lang"],
                               "reasons": reasons, "confidence": g["confidence"], **{k: v for k, v in p.items() if v and k != "forced"}}
    review = [{"a": a["name"], "b": b["key"], "distance": d, "merged": join,
               **({} if join else {"key": a["key"]})} for a, b, d, join in pairs]
    print("MASTER", len(catalogue), "products", len(review), "pairs", sum(p["merged"] for p in review), "merged",
          sum(bool(o.get("priceReview")) for g in groups for o in g["offers"]), "price anomalies", flush=True)
    return groups, {"products": catalogue, "signatures": signatures, "review": review}
