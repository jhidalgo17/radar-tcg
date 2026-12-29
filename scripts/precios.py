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

import html

from common import (CONFIG, DATA, SetIndex, group_offers, guess_language, is_pokemon_tcg, language, load_json, parse_jsonld,
                    parse_price, parse_shopify, parse_woocommerce, product_type, save_json, set_brief,
                    woo_formats)

import threading
from concurrent.futures import ThreadPoolExecutor

DELAY = 1.0  # between requests to the same store (stores are read in parallel)
_local = threading.local()


def use_store(store):
    """Each worker thread gets its own session, always identified as the Radar TCG robot."""
    s = requests.Session()
    s.headers.update({"User-Agent": CONFIG["user_agent"], "Accept-Language": "es-ES,es;q=0.9"})
    _local.session = s
BLOCK_HINTS = re.compile(r"captcha|robot check|access denied|are you a human|cf-chl|unusual traffic", re.I)


class Unavailable(RuntimeError):
    """The store stopped answering half way: a partial catalogue would look like products vanishing."""


def get(url, **kw):
    """GET with one retry for the usual hiccups (dropped connection, rate limit, server error)."""
    for attempt in (1, 2):
        time.sleep(DELAY if attempt == 1 else DELAY * 5)
        try:
            r = _local.session.get(url, timeout=25, **kw)
        except requests.ConnectionError:
            if attempt == 2:
                raise
            continue
        if r.status_code != 429 and r.status_code < 500:
            break
    return r


def check_partial(r, found):
    if found and (r.status_code == 429 or r.status_code >= 500):
        raise Unavailable(f"HTTP {r.status_code} a mitad de catálogo")


def try_shopify(store):
    found, page = [], 1
    base = store["url"].rstrip("/") + (f"/collections/{store['collection']}" if store.get("collection") else "")
    while page <= 40:
        r = get(f"{base}/products.json", params={"limit": 250, "page": page})
        check_partial(r, found)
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
            check_partial(r, found)
            if r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
                return None if not found and page == 1 else found
            products = r.json()
            if not products:
                break
            ids = [vid for p in products for vid in woo_formats(p)]
            children = {}
            for offset in range(0, len(ids), 100):
                response = get(f"{store['url'].rstrip('/')}/wp-json/wc/store/v1/products",
                               params={"type": "variation", "per_page": 100,
                                       "include": ",".join(map(str, ids[offset:offset+100]))})
                check_partial(response, products)
                if response.status_code == 200 and "json" in response.headers.get("content-type", ""):
                    children.update({v["id"]: v for v in response.json() if v.get("id") in ids})
            found += parse_woocommerce(products, children)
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


def parse_vtex(payload, base):
    """VTEX public catalogue API (/api/catalog_system/pub/products/search)."""
    out = []
    for p in payload:
        item = (p.get("items") or [{}])[0]
        offer = ((item.get("sellers") or [{}])[0]).get("commertialOffer") or {}
        price = parse_price(offer.get("Price"))
        if not price:
            continue
        link = p.get("link") or ""
        path = re.sub(r"^https?://[^/]+", "", link)
        img = ((item.get("images") or [{}])[0]).get("imageUrl")
        out.append({"title": p.get("productName", ""), "price": price,
                    "available": (offer.get("AvailableQuantity") or 0) > 0,
                    "url": base.rstrip("/") + path, "image": img})
    return out


def try_vtex(store):
    found = []
    for start in range(0, 500, 50):
        r = get(f"{store['url'].rstrip('/')}/api/catalog_system/pub/products/search",
                params={"ft": "pokemon", "_from": start, "_to": start + 49})
        if r.status_code not in (200, 206) or "json" not in r.headers.get("content-type", ""):
            if not found:
                raise RuntimeError(f"HTTP {r.status_code}")
            break
        items = parse_vtex(r.json(), store["url"])
        found += items
        if len(r.json()) < 50:
            break
    return found


def try_categories(store):
    """Category listing pages (PrestaShop), following ?page=N while there is a next page."""
    found = []
    for cat in store["categorias"]:
        for page in range(1, 16):
            r = get(cat, params={"page": page} if page > 1 else None)
            check_partial(r, found)
            if r.status_code != 200:
                if not found:
                    raise RuntimeError(f"HTTP {r.status_code}")
                break
            items = parse_prestashop(r.text, store["url"]) or parse_jsonld(r.text, r.url)
            found += items
            if not items or 'rel="next"' not in r.text:
                break
    return found


def parse_awin_feed(rows):
    """Rows of an Awin product feed (CSV dicts). Column names differ slightly between feed formats."""
    out = []
    for r in rows:
        title = r.get("product_name") or r.get("title") or ""
        price = parse_price(r.get("search_price") or r.get("price") or r.get("store_price"))
        if not title or price is None:
            continue
        stock = (r.get("in_stock") or r.get("availability") or r.get("stock_status") or "1").lower()
        out.append({"title": title, "price": price,
                    "available": stock in ("1", "yes", "true", "in stock", "in_stock", "instock", "en stock"),
                    "url": r.get("aw_deep_link") or r.get("link") or r.get("merchant_deep_link"),
                    "image": r.get("merchant_image_url") or r.get("aw_image_url") or r.get("image_link")})
    return out


def awin_stores():
    """Big chains through their official Awin product feeds (needs the AWIN_FEED_KEY secret).

    Returns [(store, items, status)] for every advertiser feed the publisher has been approved for.
    """
    import csv
    import gzip
    import io
    import os
    key = os.environ.get("AWIN_FEED_KEY")
    if not key:
        return []
    s = requests.Session()
    s.headers.update({"User-Agent": CONFIG["user_agent"]})
    r = s.get(f"https://productdata.awin.com/datafeed/list/apikey/{key}", timeout=60)
    if r.status_code != 200:
        print("awin: lista de feeds HTTP", r.status_code)
        return []
    out = []
    for feed in csv.DictReader(io.StringIO(r.text)):
        if (feed.get("Membership Status") or "").lower() not in ("active", "joined") or not feed.get("URL"):
            continue
        name = feed.get("Advertiser Name") or "Awin"
        store = {"id": "awin-" + re.sub(r"[^a-z0-9]+", "", name.lower())[:20], "name": name,
                 "url": "https://www.awin.com", "kind": "big"}
        try:
            d = s.get(feed["URL"], timeout=180)
            raw = gzip.decompress(d.content) if d.content[:2] == b"\x1f\x8b" else d.content
            rows = csv.DictReader(io.StringIO(raw.decode("utf-8", "replace")))
            items = [i for i in parse_awin_feed(rows) if is_pokemon_tcg(i["title"])]
            out.append((store, items, {"ok": bool(items), "metodo": "awin", "productos": len(items)}
                        if items else {"ok": False, "error": "awin: 0 productos de Pokémon TCG"}))
        except Exception as exc:  # noqa: BLE001
            out.append((store, [], {"ok": False, "error": f"awin: {exc}"[:120]}))
    return out


def parse_woo_html(page):
    """WooCommerce product grid (search or category page) when the Store API is switched off."""
    out = []
    for m in re.finditer(r'<(li|div)[^>]+class="([^"]*\b(?:product|type-product)\b[^"]*)"[^>]*>', page):
        cls = m.group(2)
        if m.group(1) == "div" and "type-product" not in cls:
            continue
        block = page[m.end():m.end() + 6000]
        block = block.split("</li>")[0] if m.group(1) == "li" else block
        link = re.search(r'<a[^>]+href="([^"]+)"[^>]*class="[^"]*(?:woocommerce-LoopProduct-link|woocommerce-loop-product__link)', block) \
            or re.search(r'<a[^>]+href="([^"]+)"', block)
        title = re.search(r'class="[^"]*(?:woocommerce-loop-product__title|product-title|product_title)[^"]*"[^>]*>(.*?)</', block, re.S) \
            or re.search(r"<h[23][^>]*>(.*?)</h[23]>", block, re.S)
        prices = re.findall(r'woocommerce-Price-amount[^>]*>(?:<bdi>)?\s*([^<]*?)(?:&nbsp;|\s)*<', block)
        if "<ins" in block:
            ins = re.search(r"<ins[^>]*>.*?woocommerce-Price-amount[^>]*>(?:<bdi>)?\s*([^<]*?)(?:&nbsp;|\s)*<", block, re.S)
            prices = [ins.group(1)] if ins else prices
        if not (link and title and prices):
            continue
        price = parse_price(prices[-1] if "<ins" not in block else prices[0])
        if price is None:
            continue
        img = re.search(r'<img[^>]+(?:data-src|src)="([^"]+)"', block)
        out.append({"title": html.unescape(re.sub(r"<[^>]+>", "", title.group(1)).strip()), "price": price,
                    "available": "outofstock" not in cls, "url": link.group(1), "image": img.group(1) if img else None})
    return out


def parse_prestashop16(page):
    """Older PrestaShop themes: a.product_img_link with title + span.price.product-price."""
    out = []
    for m in re.finditer(r'<a[^>]+class="product_img_link"[^>]+href="([^"]+)"[^>]+title="([^"]+)"', page):
        block = page[m.end():m.end() + 4000]
        p = re.search(r'class="price product-price"[^>]*>(?:\s*<span[^>]*></span>)?\s*([^<]+)<', block)
        if not p:
            continue
        price = parse_price(p.group(1))
        img = re.search(r'<img[^>]+src="([^"]+)"', block)
        if price:
            out.append({"title": html.unescape(m.group(2)), "price": price,
                        "available": not re.search(r"agotado|sin stock|out of stock", block[:1500], re.I),
                        "url": m.group(1), "image": img.group(1) if img else None})
    return out


MAGENTO_QUERY = ("{products(search:\"%s\",pageSize:100,currentPage:%d){total_count items{name url_key url_suffix "
                 "stock_status small_image{url} price_range{minimum_price{final_price{value}}}}}}")


def parse_magento(payload, base):
    out = []
    for it in ((payload.get("data") or {}).get("products") or {}).get("items") or []:
        price = parse_price((((it.get("price_range") or {}).get("minimum_price") or {}).get("final_price") or {}).get("value"))
        if price is None:
            continue
        out.append({"title": it.get("name", ""), "price": price, "available": it.get("stock_status") == "IN_STOCK",
                    "url": f"{base.rstrip('/')}/{it.get('url_key')}{it.get('url_suffix') or '.html'}",
                    "image": (it.get("small_image") or {}).get("url")})
    return out


def try_reader(store):
    """Custom readers chosen by the discovery robot (store['lector'])."""
    kind, base, found = store["lector"], store["url"].rstrip("/"), []
    if kind == "magento":
        for page in range(1, 6):
            r = _local.session.post(f"{base}/graphql", json={"query": MAGENTO_QUERY % ("pokemon", page)}, timeout=25)
            time.sleep(DELAY)
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}")
            items = parse_magento(r.json(), base)
            found += items
            if len(items) < 100:
                break
        return found
    tpl = store.get("search")
    for page in range(1, 8):
        url = tpl.format(q="pokemon", page=page) if "{page}" in tpl else (tpl.format(q="pokemon") if page == 1 else None)
        if not url:
            break
        r = get(url)
        check_partial(r, found)
        if r.status_code != 200:
            if not found:
                raise RuntimeError(f"HTTP {r.status_code}")
            break
        parser = {"woo_html": parse_woo_html, "prestashop16": parse_prestashop16}.get(kind)
        items = parser(r.text) if parser else parse_jsonld(r.text, r.url)
        found += items
        if not items:
            break
    return found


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
    use_store(store)
    methods = [("shopify", try_shopify), ("woocommerce", try_woocommerce), ("busqueda", try_search_page)]
    if store.get("lector"):
        methods = [(store["lector"], try_reader)]
    elif store.get("vtex"):
        methods = [("vtex", try_vtex)]
    elif store.get("categorias"):
        methods = [("categorias", try_categories)]
    elif store["kind"] == "big" and not store.get("collection"):
        methods = [("busqueda", try_search_page)]
    last_error = "sin resultados"
    for name, fn in methods:
        try:
            items = fn(store)
        except Unavailable as exc:
            last_error = str(exc)
            break
        except Exception as exc:  # noqa: BLE001 - one store must never break the run
            last_error = str(exc)[:120]
            continue
        if items is None:
            continue
        items = [i for i in items if is_pokemon_tcg(i["title"], store.get("pokemon_only", False))]
        items = list({i["url"]: i for i in items}.values())  # the same product can come from two searches
        if items:
            return items, {"ok": True, "metodo": name, "productos": len(items)}
        last_error = f"{name}: 0 productos de Pokémon TCG"
    return [], {"ok": False, "error": last_error}


KEEP_HOURS = 72


def keep_failed(status, prev_offers, prev_status, now):
    """A store that fails keeps its previous offers (marked `viejo`) for up to KEEP_HOURS."""
    kept = []
    for sid, st in status.items():
        mine = [o for o in prev_offers.values() if o["store"] == sid
                and is_pokemon_tcg(o["title"], pokemon_only=True)]
        if st["ok"] or not mine:
            continue
        since = prev_status.get(sid, {}).get("caida") or now
        if dt.datetime.fromisoformat(now) - dt.datetime.fromisoformat(since) > dt.timedelta(hours=KEEP_HOURS):
            continue
        kept += [dict(o, viejo=True, type=product_type(o["title"], o.get("type") or "other"),
                      lang=o.get("lang") or language(o["title"]), set=o.get("set")) for o in mine]
        st["caida"] = since
        st["error"] = f"{st.get('error', '')} (se muestran los datos anteriores)".strip()
    return kept


def catalog_status(groups, now):
    return {"actualizado": now, "ofertas": sum(len(g["offers"]) for g in groups), "productos": len(groups)}


def main():
    sets = SetIndex(load_json(DATA / "sets.json", {"sets": []})["sets"])
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    offers, status = [], {}
    only = set(sys.argv[1:])
    stores = list(CONFIG["stores"])
    known = {s["id"] for s in stores}
    names = {s["name"].lower() for s in stores}
    disc = load_json(DATA / "descubiertas.json", {})
    for st in stores:
        st["pais"] = st.get("pais") or (disc.get("configuradas", {}).get(st["id"]) or {}).get("pais")
    for entry in disc.get("tiendas", {}).values():
        cfg = entry.get("config")
        # the same shop can answer on two domains (.es and .com): keep it once
        if cfg and cfg["id"] not in known and cfg["name"].lower() not in names:
            stores.append(cfg)
            known.add(cfg["id"])
            names.add(cfg["name"].lower())
    stores = [s for s in stores if not only or s["id"] in only]
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(lambda st: (st, *scrape(st)), stores))
    if not only:
        results += awin_stores()
    for store, items, st in results:
        status[store["id"]] = {"nombre": store["name"], "tipo": store["kind"], "url": store["url"],
                               "pais": store.get("pais"), **st}
        print(store["id"], st, flush=True)
        for i in items:
            found = sets.match(i["title"], i.get("hint", ""))
            kind = product_type(i["title"], product_type(i.get("hint", "")))
            offers.append({**i, "store": store["id"], "type": kind,
                           "lang": guess_language(i["title"], i.get("url") or "", found, store.get("pais")),
                           "set": found["id"] if found else None})

    prev_data = load_json(DATA / "precios.json", {})
    prev_offers = {o["url"]: o for g in prev_data.get("grupos", []) for o in g["offers"]}
    tracked = {o["store"] for o in prev_offers.values()}
    offers += keep_failed(status, prev_offers, prev_data.get("tiendas", {}), now)

    overrides = load_json(DATA / "agrupar.json", {})
    from maestro import build
    from visual import collect
    groups = group_offers(offers, overrides=overrides, profiles=True)
    photos = load_json(DATA / "fotos.json", {})
    registry = load_json(DATA / "maestro.json", {}).get("signatures", {})
    if not only:
        collect(groups, photos)
        save_json(DATA / "fotos.json", photos)
    groups, master = build(groups, prev_data.get("grupos", []), photos, registry, overrides)
    save_json(DATA / "maestro.json", master)
    seen = load_json(DATA / "vistos.json", {})
    history = load_json(DATA / "historial.json", {})
    today = now[:10]
    changes = []
    drop_pct = CONFIG.get("avisos", {}).get("bajada_minima_pct", 5) / 100
    for g in groups:
        pts = history.setdefault(g["key"], [])
        if g["best"] is not None:
            if pts and pts[-1][0] == today:
                pts[-1][1] = min(pts[-1][1], g["best"])
            else:
                pts.append([today, g["best"]])
            del pts[:-CONFIG["history_points"]]
        info = seen.setdefault(g["key"], {"visto": now})
        for o in g["offers"]:
            if o.get("viejo") or o.get("priceReview"):
                continue
            old = prev_offers.get(o["url"])
            base = {"key": g["key"], "tienda": o["store"], "url": o["url"], "precio": o["price"]}
            if old is None:
                if o["store"] in tracked:  # store was already tracked: real new listing
                    changes.append({**base, "tipo": "nuevo", "disponible": o["available"]})
            elif o["available"] and not old.get("available"):
                changes.append({**base, "tipo": "reposicion"})
                info["repuesto"] = now
            elif o["available"] and old.get("price") and o["price"] <= old["price"] * (1 - drop_pct):
                changes.append({**base, "tipo": "bajada", "antes": old["price"]})
        g["visto"] = info["visto"]
        g["repuesto"] = info.get("repuesto")
    if sum(1 for c in changes if c["tipo"] == "nuevo") > 80:  # a store's catalogue changed shape: not news
        changes = [c for c in changes if c["tipo"] != "nuevo"]

    for g in groups:
        for o in g["offers"]:
            o.pop("hint", None)
    used = {g["set"] for g in groups if g.get("set")}
    set_info = {s["id"]: set_brief(s) for s in sets.by_id.values() if s["id"] in used}
    # precios.json only changes when the data does (keeps the git history small);
    # the time of the last check goes to the tiny estado.json
    save_json(DATA / "precios.json", {"tiendas": status, "sets": set_info, "grupos": groups})
    summary = catalog_status(groups, now)
    save_json(DATA / "estado.json", summary)
    save_json(DATA / "vistos.json", seen)
    save_json(DATA / "historial.json", history)
    if changes:
        log = load_json(DATA / "cambios.json", {}).get("cambios", [])
        for c in changes:
            c["fecha"] = now
        save_json(DATA / "cambios.json", {"cambios": (changes + log)[:300], "ultimos": len(changes)})
    else:
        old = load_json(DATA / "cambios.json", {})
        if old.get("ultimos"):
            save_json(DATA / "cambios.json", {**old, "ultimos": 0})
    print(f"{summary['ofertas']} ofertas, {len(groups)} productos, {len(changes)} cambios")


if __name__ == "__main__":
    main()
