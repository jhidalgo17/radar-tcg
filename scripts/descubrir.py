"""Store discovery robot: probes every candidate shop and keeps the ones the price robot can read.

Candidates: scripts/candidatas.json (online TCG shops found by searching) plus the websites of
specialised shops on the OpenStreetMap map. For each domain it tries, in order: a Shopify
"pokemon" collection, the whole Shopify catalogue, the WooCommerce Store API and a PrestaShop
search. A shop that sells at least MIN_PRODUCTS sealed Pokémon TCG products goes into
docs/data/descubiertas.json, which precios.py reads as extra stores.
"""
import datetime as dt
import json
import re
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


FINGERPRINTS = [("woocommerce", r"wp-content|woocommerce"), ("prestashop", r"prestashop|/modules/ps_"),
                ("magento", r"Magento|mage/cookies|/static/version"), ("shopify", r"cdn\.shopify\.com"),
                ("wix", r"wix\.com|wixstatic"), ("jumpseller", r"jumpseller"), ("vtex", r"vtex"),
                ("odoo", r"odoo"), ("ecwid", r"ecwid"), ("salesforce", r"demandware|salesforce"),
                ("cloudflare", r"cf-chl|Just a moment")]


def fingerprint(text):
    return next((name for name, pat in FINGERPRINTS if re.search(pat, text[:200000], re.I)), "desconocida")


def allowed(base, path):
    """Respect robots.txt for the pages a custom reader will read."""
    from urllib import robotparser
    rp = robotparser.RobotFileParser()
    try:
        r = requests.get(f"{base}/robots.txt", timeout=TIMEOUT, headers={"User-Agent": CONFIG["user_agent"]})
        if r.status_code != 200:
            return True
        rp.parse(r.text.splitlines())
        return rp.can_fetch(CONFIG["user_agent"], base + path)
    except requests.RequestException:
        return True


JSONLD_SEARCH = ["/search?q={q}", "/buscar?q={q}", "/busqueda?q={q}", "/es/search?q={q}", "/catalogsearch/result/?q={q}",
                 "/?s={q}", "/productos?q={q}", "/tienda?search={q}"]


def probe_custom(s, base):
    """Readers for shops outside the standard platforms. Returns (extra config, info) or (None, None)."""
    from precios import MAGENTO_QUERY, parse_magento, parse_woo_html
    from common import parse_jsonld
    woo_paths = [("/?s=pokemon&post_type=product", "/page/{page}/?s={q}&post_type=product")] + [
        (f"/{cat}/{slug}/", f"/{cat}/{slug}/page/{{page}}/")
        for cat in ("categoria-producto", "product-category", "categoria")
        for slug in ("pokemon", "pokemon-tcg", "cartas-pokemon", "tcg/pokemon")]
    for path, tpl in woo_paths:
        if not allowed(base, path):
            continue
        r = s.get(base + path, timeout=TIMEOUT)
        if r.status_code != 200:
            continue
        items = [i for i in parse_woo_html(r.text) if is_pokemon_tcg(i["title"], True)]
        if len(items) >= MIN_PRODUCTS:
            return ({"lector": "woo_html", "pokemon_only": True, "search": base + tpl},
                    {"metodo": "woo_html", "productos": len(items)})
    r = s.post(f"{base}/graphql", json={"query": MAGENTO_QUERY % ("pokemon", 1)}, timeout=TIMEOUT)
    if r.status_code == 200 and "json" in r.headers.get("content-type", ""):
        try:
            items = [i for i in parse_magento(r.json(), base) if is_pokemon_tcg(i["title"])]
        except (ValueError, AttributeError):
            items = []
        if len(items) >= MIN_PRODUCTS:
            return {"lector": "magento"}, {"metodo": "magento", "productos": len(items)}
    for tpl in JSONLD_SEARCH:
        path = tpl.format(q="pokemon")
        if not allowed(base, path):
            continue
        r = s.get(base + path, timeout=TIMEOUT)
        if r.status_code != 200:
            continue
        items = [i for i in parse_jsonld(r.text, r.url) if is_pokemon_tcg(i["title"], True)]
        if len(items) >= MIN_PRODUCTS:
            return ({"lector": "jsonld", "pokemon_only": True, "search": base + tpl},
                    {"metodo": "jsonld", "productos": len(items)})
    return None, None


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
                continue
            extra, info = probe_custom(s, base)
            if extra:
                return {"url": base, **extra}, info
            home = s.get(base, timeout=TIMEOUT)
            if home.status_code == 200:
                last = f"{last} · plataforma: {fingerprint(home.text)}"
        except requests.RequestException as exc:
            last = type(exc).__name__
    return None, {"error": last}


SHIP_WORDS = re.compile(r"espa(ñ|n)a|spain|espagne|spanien|spagna|europ|\bue\b|\beu\b|worldwide|international|internacional|todo el mundo|all countries", re.I)
COUNTRY_NAMES = {"ES": "España"}


def ship_check(s, base, platform):
    """Where is the shop and does it ship to Spain? Returns (country code or None, True/False/None)."""
    host = urlparse(base).netloc.lower()
    country = None
    try:
        if platform == "shopify":
            r = s.get(f"{base}/meta.json", timeout=TIMEOUT)
            if is_json(r):
                country = (r.json().get("country") or "").upper() or None
        if not country and host.endswith(".es"):
            country = "ES"
        home = s.get(base, timeout=TIMEOUT)
        text = home.text if home.status_code == 200 else ""
        if not country and re.search(r"espa(ñ|n)a", text, re.I) and re.search(r"\+34|\bCIF\b|\bNIF\b|\b[ABG]-?\d{8}\b", text):
            country = "ES"
        if not country and re.search(r'<html[^>]+lang="es', text, re.I) and "€" in text:
            country = "ES"  # Spanish-language shop selling in euros
        if country == "ES":
            return "ES", True
        # Shopify themes list the countries the shop sells to in the localization form
        loc = re.search(r'<form[^>]+localization[\s\S]{0,20000}?</form>', text)
        if loc and re.search(r'value="ES"|>\s*(España|Spain)\b', loc.group(0)):
            return country, True
        if platform == "shopify":
            pol = s.get(f"{base}/policies/shipping-policy", timeout=TIMEOUT)
            if pol.status_code == 200 and SHIP_WORDS.search(re.sub(r"<[^>]+>", " ", pol.text)):
                return country, True
    except requests.RequestException:
        pass
    return country, None


def slug(text):
    import re
    return re.sub(r"[^a-z0-9]+", "", strip_accents(text))[:24] or "tienda"


def main():
    only = set(sys.argv[1:])
    cands = load_json(ROOT / "scripts" / "candidatas.json", [])
    incremental = only == {"--new"}
    if incremental:
        only.clear()
    configured = {urlparse(s["url"]).netloc.lower().removeprefix("www.") for s in CONFIG["stores"]}
    cands = [c for c in cands if c["dominio"] not in configured and (not only or c["dominio"] in only)]
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    previous = load_json(DATA / "descubiertas.json", {}).get("tiendas", {})

    if incremental:
        cands = [c for c in cands if c["dominio"] not in previous]
        if not cands:
            return

    def run(c):
        store, info = probe(c["dominio"], c.get("pokemon_only", False))
        if store:
            country, ships = ship_check(session(), store["url"], info["metodo"])
            if ships is not True and c.get("pais_lista") == "ES":
                country, ships = "ES", True  # listed as a Spanish shop by a curated source (AlertaTCG / search)
            info.update(pais=country, envia_es=ships)
        return c, store, info

    results = dict(previous) if only or incremental else {}
    # where the hand-configured stores are, for the flag in the web
    configured_info = load_json(DATA / "descubiertas.json", {}).get("configuradas", {}) if incremental else {}
    for st in ([] if incremental else CONFIG["stores"]):
        country, ships = ship_check(session(), st["url"], "shopify")
        configured_info[st["id"]] = {"pais": country, "envia_es": ships}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for c, store, info in pool.map(run, cands):
            entry = {"nombre": c["nombre"], "dominio": c["dominio"], "fuente": c.get("fuente"), "revisada": now, **info}
            if store and info.get("envia_es") is not True:
                entry["descartada"] = "no consta que esté en España ni que envíe a España"
            elif store:
                entry["config"] = {"id": slug(c["nombre"]) + "-" + slug(c["dominio"].split(".")[0])[:6],
                                   "name": c["nombre"], "kind": "tcg", "pais": info.get("pais"), **store}
            results[c["dominio"]] = entry
            print(c["dominio"], "OK" if store else "--", info, flush=True)
    ok = sum(1 for e in results.values() if e.get("config"))
    save_json(DATA / "descubiertas.json", {"revisado": now, "candidatas": len(results), "validas": ok,
                                           "configuradas": configured_info, "tiendas": results})
    print(f"{ok} tiendas válidas de {len(results)} candidatas")


if __name__ == "__main__":
    main()
