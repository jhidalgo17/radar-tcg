"""Price robot: reads Pokémon TCG sealed products from each store and builds docs/data/precios.json.

For each store it tries, in order: Shopify public JSON, WooCommerce Store API, and the HTML
search page (JSON-LD, PrestaShop cards, Amazon cards). A store that blocks the robot is
reported in the status table instead of breaking the run.
"""
import datetime as dt
import re
import sys
import time
from urllib.parse import quote_plus

import requests

from common import (CONFIG, DATA, group_offers, is_pokemon_tcg, language, load_json, parse_jsonld,
                    parse_price, parse_shopify, parse_woocommerce, product_type, save_json, html)

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": CONFIG["user_agent"], "Accept-Language": "es-ES,es;q=0.9"})
DELAY = 1.0
BLOCK_HINTS = re.compile(r"captcha|robot check|access denied|are you a human|cf-chl|unusual traffic", re.I)


def get(url, **kw):
    time.sleep(DELAY)
    r = SESSION.get(url, timeout=25, **kw)
    return r


def try_shopify(store):
    found, page = [], 1
    while page <= 25:
        r = get(f"{store['url'].rstrip('/')}/products.json", params={"limit": 250, "page": page})
        if r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
            return None if page == 1 else found
        items = parse_shopify(r.json(), store["url"])
        if not items:
            break
        found += items
        page += 1
    return found


def try_woocommerce(store):
    found = []
    for term in CONFIG["search_terms"][:2]:
        page = 1
        while page <= 10:
            r = get(f"{store['url'].rstrip('/')}/wp-json/wc/store/v1/products",
                    params={"search": term, "per_page": 100, "page": page})
            if r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
                return None if not found and page == 1 else found
            items = parse_woocommerce(r.json())
            if not items:
                break
            found += items
            page += 1
    return found


ARTICLE_RE = re.compile(r'<article[^>]*class="[^"]*product-miniature[^"]*"(.*?)</article>', re.S)
AMAZON_RE = re.compile(r'data-component-type="s-search-result"(.*?)(?=data-component-type="s-search-result"|$)', re.S)


def parse_prestashop(page, base):
    out = []
    for block in ARTICLE_RE.findall(page):
        m = re.search(r'product-title[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        p = re.search(r'class="price"[^>]*>(.*?)</span>', block, re.S)
        if not m or not p:
            continue
        price = parse_price(re.sub(r"<[^>]+>", "", p.group(1)))
        if price is None:
            continue
        img = re.search(r'<img[^>]+(?:data-full-size-image-url|src)="([^"]+)"', block)
        title = html.unescape(re.sub(r"<[^>]+>", "", m.group(2)).strip())
        alt = re.search(r'<img[^>]+alt="([^"]+)"', block)
        if (title.endswith("...") or title.endswith("…")) and alt:
            title = html.unescape(alt.group(1)).split(" | ")[0].strip()
        out.append({"title": title, "price": price,
                    "available": not re.search(r"agotado|sin stock|out of stock", block, re.I),
                    "url": m.group(1), "image": img.group(1) if img else None})
    return out


def parse_amazon(page):
    out = []
    for block in AMAZON_RE.findall(page):
        t = re.search(r"<h2[^>]*>.*?<span[^>]*>(.*?)</span>", block, re.S)
        p = re.search(r'class="a-offscreen">([^<]+)<', block)
        a = re.search(r'href="(/[^"]*?/dp/[A-Z0-9]{10})', block)
        if not (t and p and a):
            continue
        price = parse_price(p.group(1))
        if price is None:
            continue
        img = re.search(r'class="s-image"[^>]+src="([^"]+)"', block)
        out.append({"title": html.unescape(t.group(1).strip()), "price": price, "available": True,
                    "url": "https://www.amazon.es" + a.group(1), "image": img.group(1) if img else None})
    return out


def try_search_page(store):
    tpl = store.get("search") or (store["url"].rstrip("/") + "/buscar?controller=search&s={q}")
    found = []
    for term in CONFIG["search_terms"][:2]:
        r = get(tpl.format(q=quote_plus(term)))
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        if BLOCK_HINTS.search(r.text[:20000]) and len(r.text) < 400000:
            raise RuntimeError("bloqueada (captcha o anti-bots)")
        page = r.text
        items = parse_amazon(page) if "amazon." in tpl else []
        items = items or parse_prestashop(page, store["url"]) or parse_jsonld(page, r.url)
        found += items
    return found


def scrape(store):
    methods = [("shopify", try_shopify), ("woocommerce", try_woocommerce), ("busqueda", try_search_page)]
    if store["kind"] == "big":
        methods = [("busqueda", try_search_page)]
    last_error = "sin resultados"
    for name, fn in methods:
        try:
            items = fn(store)
        except Exception as exc:  # noqa: BLE001 - one store must never break the run
            last_error = str(exc)[:120]
            continue
        if items is None:
            continue
        items = [i for i in items if is_pokemon_tcg(i["title"])]
        if items:
            return items, {"ok": True, "metodo": name, "productos": len(items)}
        last_error = f"{name}: 0 productos de Pokémon TCG"
    return [], {"ok": False, "error": last_error}


def main():
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    offers, status = [], {}
    only = set(sys.argv[1:])
    for store in CONFIG["stores"]:
        if only and store["id"] not in only:
            continue
        items, st = scrape(store)
        status[store["id"]] = {"nombre": store["name"], "tipo": store["kind"], **st}
        print(store["id"], st, flush=True)
        for i in items:
            offers.append({**i, "store": store["id"], "type": product_type(f"{i['title']} {i.get('hint', '')}"),
                           "lang": language(i["title"])})

    overrides = load_json(DATA / "agrupar.json", {})
    groups = group_offers(offers, overrides=overrides)
    previous = {g["key"]: g for g in load_json(DATA / "precios.json", {}).get("grupos", [])}

    history = load_json(DATA / "historial.json", {})
    today = now[:10]
    changes = []
    for g in groups:
        pts = history.setdefault(g["key"], [])
        if g["best"] is not None:
            if pts and pts[-1][0] == today:
                pts[-1][1] = min(pts[-1][1], g["best"])
            else:
                pts.append([today, g["best"]])
            del pts[:-CONFIG["history_points"]]
        old = previous.get(g["key"])
        if old:
            if old.get("best") is None and g["best"] is not None:
                changes.append({"key": g["key"], "tipo": "reposicion", "precio": g["best"]})
            elif old.get("best") and g["best"] and g["best"] < old["best"] - 0.009:
                changes.append({"key": g["key"], "tipo": "bajada", "antes": old["best"], "precio": g["best"]})
        elif previous and g["best"] is not None:
            changes.append({"key": g["key"], "tipo": "nuevo", "precio": g["best"]})
    if sum(1 for c in changes if c["tipo"] == "nuevo") > 60:  # a store or the grouping changed: not real news
        changes = [c for c in changes if c["tipo"] != "nuevo"]

    save_json(DATA / "precios.json", {"actualizado": now, "tiendas": status, "grupos": groups})
    save_json(DATA / "historial.json", history)
    save_json(DATA / "cambios.json", {"actualizado": now, "cambios": changes})
    print(f"{len(offers)} ofertas, {len(groups)} productos, {len(changes)} cambios")


if __name__ == "__main__":
    main()
