"""Store discovery robot: probes every candidate shop and keeps the ones the price robot can read.

Candidates: scripts/candidatas.json (online TCG shops found by searching) plus the websites of
specialised shops on the OpenStreetMap map. For each domain it tries, in order: a Shopify
"pokemon" collection, the whole Shopify catalogue, the WooCommerce Store API and a PrestaShop
search. A shop that sells at least MIN_PRODUCTS sealed Pokémon TCG products goes into
docs/data/descubiertas.json, which precios.py reads as extra stores.
"""
import datetime as dt
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import requests

from common import CONFIG, DATA, ROOT, is_pokemon_tcg, load_json, save_json, strip_accents

MIN_PRODUCTS = 3
TIMEOUT = 15
COLLECTIONS = ["pokemon-tcg", "pokemon", "cartas-pokemon", "pokemon-tcg-1", "tcg-pokemon", "pokemon-jcc"]
PS_SEARCH = ["/buscar?controller=search&s=pokemon", "/es/buscar?controller=search&s=pokemon",
             "/busqueda?controller=search&s=pokemon", "/es/busqueda?controller=search&s=pokemon"]


def session():
    s = requests.Session()
    s.headers.update({"User-Agent": CONFIG["user_agent"], "Accept-Language": "es-ES,es;q=0.9"})
    return s


def is_json(r):
    return r.status_code == 200 and "json" in r.headers.get("content-type", "")


def probe(domain, pokemon_only=False):
    """Return (store config dict or None, info dict)."""
    from common import parse_shopify, parse_woocommerce
    from precios import parse_prestashop
    s = session()
    last = "sin respuesta"
    for base in (f"https://{domain}", f"https://www.{domain}"):
        try:
            # Shopify: a Pokémon collection first (cheap), then the catalogue
            for col in COLLECTIONS:
                r = s.get(f"{base}/collections/{col}/products.json", params={"limit": 250}, timeout=TIMEOUT)
                if is_json(r):
                    items = [i for i in parse_shopify(r.json(), base) if is_pokemon_tcg(i["title"], True)]
                    if len(items) >= MIN_PRODUCTS:
                        return {"url": base, "collection": col, "pokemon_only": True}, {"metodo": "shopify", "productos": len(items)}
            r = s.get(f"{base}/products.json", params={"limit": 250}, timeout=TIMEOUT)
            if is_json(r):
                items = [i for i in parse_shopify(r.json(), base) if is_pokemon_tcg(i["title"], pokemon_only)]
                if len(items) >= MIN_PRODUCTS or (r.json().get("products") and len(r.json()["products"]) == 250):
                    return {"url": base, "pokemon_only": pokemon_only}, {"metodo": "shopify", "productos": len(items)}
                last = f"shopify: {len(items)} productos de Pokémon"
            r = s.get(f"{base}/wp-json/wc/store/v1/products", params={"search": "pokemon", "per_page": 100}, timeout=TIMEOUT)
            if is_json(r) and isinstance(r.json(), list):
                items = [i for i in parse_woocommerce(r.json()) if is_pokemon_tcg(i["title"], True)]
                if len(items) >= MIN_PRODUCTS:
                    return {"url": base, "pokemon_only": True}, {"metodo": "woocommerce", "productos": len(items)}
                last = f"woocommerce: {len(items)} productos de Pokémon"
            for path in PS_SEARCH:
                r = s.get(base + path, timeout=TIMEOUT)
                if r.status_code == 200 and "product-miniature" in r.text:
                    items = [i for i in parse_prestashop(r.text, base) if is_pokemon_tcg(i["title"], True)]
                    if len(items) >= MIN_PRODUCTS:
                        return ({"url": base, "pokemon_only": True,
                                 "search": base + path.replace("s=pokemon", "s={q}")},
                                {"metodo": "prestashop", "productos": len(items)})
                    last = f"prestashop: {len(items)} productos de Pokémon"
                    break
            if r.status_code in (401, 403, 429, 451, 503):
                last = f"HTTP {r.status_code} (bloquea robots)"
        except requests.RequestException as exc:
            last = type(exc).__name__
    return None, {"error": last}


def slug(text):
    import re
    return re.sub(r"[^a-z0-9]+", "", strip_accents(text))[:24] or "tienda"


def main():
    only = set(sys.argv[1:])
    cands = load_json(ROOT / "scripts" / "candidatas.json", [])
    configured = {urlparse(s["url"]).netloc.lower().removeprefix("www.") for s in CONFIG["stores"]}
    cands = [c for c in cands if c["dominio"] not in configured and (not only or c["dominio"] in only)]
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    previous = load_json(DATA / "descubiertas.json", {}).get("tiendas", {})

    def run(c):
        store, info = probe(c["dominio"], c.get("pokemon_only", False))
        return c, store, info

    results = {} if not only else dict(previous)
    with ThreadPoolExecutor(max_workers=8) as pool:
        for c, store, info in pool.map(run, cands):
            entry = {"nombre": c["nombre"], "dominio": c["dominio"], "fuente": c.get("fuente"), "revisada": now, **info}
            if store:
                entry["config"] = {"id": slug(c["nombre"]) + "-" + slug(c["dominio"].split(".")[0])[:6],
                                   "name": c["nombre"], "kind": "tcg", **store}
            results[c["dominio"]] = entry
            print(c["dominio"], "OK" if store else "--", info, flush=True)
    ok = sum(1 for e in results.values() if e.get("config"))
    save_json(DATA / "descubiertas.json", {"revisado": now, "candidatas": len(results), "validas": ok, "tiendas": results})
    print(f"{ok} tiendas válidas de {len(results)} candidatas")


if __name__ == "__main__":
    main()
