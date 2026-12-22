"""Shipping robot: builds docs/data/envios.json (shipping cost and free-shipping minimum per store).

It reads the public pages each Spanish store has about shipping (respecting robots.txt) and keeps a
figure only when the text is unambiguous; anything doubtful stays unknown. Foreign stores are skipped:
their home page talks about their own country. scripts/envios_extra.json overrides by store id.
"""
import datetime as dt
import html
import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib import robotparser
from urllib.parse import urljoin, urlparse

import requests

from common import CONFIG, DATA, ROOT, load_json, save_json

TIMEOUT = 20
AMOUNT = r"(?:€\s?(\d{1,4}(?:[.,]\d{1,2})?)|(\d{1,4}(?:[.,]\d{1,2})?)\s?(?:€|euros?\b|eur\b))"
SHIP = re.compile(r"env[ií]o|portes|shipping", re.I)
FREE = re.compile(r"grat(?:is|uit[oa]s?)|free shipping|portes pagados", re.I)
FROM = re.compile(r"(?:a partir de|desde|superior(?:es)? (?:a|de|los)|m[aá]s de|mayor(?:es)? (?:a|de|que)|over)\s*(?:los\s)?" + AMOUNT, re.I)
ELSEWHERE = re.compile(r"portugal|francia|alemania|italia|internacional|canarias|ceuta|melilla|europa|resto de|balear", re.I)
MAINLAND = re.compile(r"pen[ií]nsula", re.I)
COST = re.compile(r"(?:(?:gastos|coste|costes|precio|tarifa) de env[ií]o|env[ií]o (?:est[aá]ndar|ordinario|peninsular|a (?:la )?pen[ií]nsula))[^.€\d]{0,60}" + AMOUNT, re.I)
# a threshold that only applies under a condition is not the store's general one
CONDITIONAL = re.compile(r"si pagas|bizum|transferencia|acumulad|socios|suscri|c[oó]digo|cup[oó]n", re.I)
NOT_A_RATE = re.compile(r"contra ?reembolso|devoluci|urgente|express|24 ?h|seguro|recargo|punto de recogida", re.I)
LINK = re.compile(r'<a[^>]+href="([^"#]+)"[^>]*>(.*?)</a>', re.I | re.S)
ABOUT_SHIPPING = re.compile(r"env[ií]o|shipping|entrega|portes", re.I)


def text_of(page):
    """Visible sentences of a page."""
    page = re.sub(r"<(script|style|noscript|svg)\b.*?</\1>", " ", page, flags=re.S | re.I)
    page = re.sub(r"</(p|div|li|tr|h\d|section|a)>|<br\s*/?>", "\n", page, flags=re.I)
    page = html.unescape(re.sub(r"<[^>]+>", " ", page)).replace("\xa0", " ")
    parts = re.split(r"\n|(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚ¡¿])", page)
    return [s for s in (" ".join(p.split()) for p in parts) if s]


def number(match):
    groups = [g for g in match.groups() if g]
    return float(groups[-1].replace(",", ".")) if groups else None


def read_rates(sentences):
    """(free_from, cost, evidence) from shipping sentences. None where unknown or contradictory."""
    free, cost, proof = set(), set(), {}
    for s in sentences:
        if len(s) > 400 or not SHIP.search(s) or CONDITIONAL.search(s) or (ELSEWHERE.search(s) and not MAINLAND.search(s)):
            continue
        if FREE.search(s):
            found, mainland = list(FROM.finditer(s)), MAINLAND.search(s)
            # "Canarias desde 70 € y Península desde 300 €": the amount after "península" is the mainland one;
            # "60 € a península, 100 € a Baleares": otherwise the first
            m = next((x for x in found if mainland and x.start() >= mainland.start()), found[0] if found else None)
            if m and 5 <= number(m) <= 500:
                free.add(number(m))
                proof.setdefault("gratis", s)
            continue
        m = COST.search(s)
        if m and not NOT_A_RATE.search(s) and len(re.findall(AMOUNT, s, re.I)) == 1 and 1 <= number(m) <= 20:
            cost.add(number(m))
            proof.setdefault("coste", s)
    pick = lambda values: values.pop() if len(values) == 1 else None  # noqa: E731
    f, c = pick(free), pick(cost)
    evidence = " · ".join(proof[k][:160] for k, v in (("gratis", f), ("coste", c)) if v is not None)
    return f, c, evidence


def shipping_links(page, base):
    """Links of the home page that talk about shipping, same site only."""
    host = urlparse(base).netloc.removeprefix("www.")
    out = []
    for href, label in LINK.findall(page):
        url = urljoin(base + "/", html.unescape(href))
        if urlparse(url).netloc.removeprefix("www.") != host:
            continue
        if ABOUT_SHIPPING.search(href) or ABOUT_SHIPPING.search(re.sub(r"<[^>]+>", " ", label)):
            out.append(url)
    return list(dict.fromkeys(out))[:4]


def probe(base):
    s = requests.Session()
    s.headers.update({"User-Agent": CONFIG["user_agent"], "Accept-Language": "es-ES,es;q=0.9"})
    robots = robotparser.RobotFileParser()
    r = s.get(f"{base}/robots.txt", timeout=TIMEOUT)
    robots.parse(r.text.splitlines() if r.status_code == 200 else [])

    def get(url):
        if not robots.can_fetch(CONFIG["user_agent"], url):
            return None
        time.sleep(1.0)
        res = s.get(url, timeout=TIMEOUT)
        return res.text if res.status_code == 200 and "html" in res.headers.get("content-type", "") else None

    home = get(base + "/")
    if home is None:
        return None
    # the shipping pages first; the home banner is only used when they say nothing
    pages = [(u, get(u)) for u in shipping_links(home, base)] + [(base + "/", home)]
    out = {}
    for url, page in pages:
        if not page:
            continue
        free, cost, proof = read_rates(text_of(page))
        for key, value in (("gratis", free), ("coste", cost)):
            if value is not None and key not in out:
                out[key] = value
                out.setdefault("fuente", url)
                out.setdefault("texto", proof)
        if "gratis" in out and "coste" in out:
            break
    return out


def main():
    stores = load_json(DATA / "precios.json", {}).get("tiendas", {})
    previous = load_json(DATA / "envios.json", {}).get("tiendas", {})
    today = dt.date.today().isoformat()
    out = {}
    def read(item):
        sid, st = item
        try:
            return sid, probe(st["url"].rstrip("/"))
        except requests.RequestException as exc:
            print(sid, "sin respuesta:", str(exc)[:80])
            return sid, None

    spanish = [(sid, st) for sid, st in sorted(stores.items()) if st.get("pais") == "ES" and st.get("url")]
    with ThreadPoolExecutor(max_workers=10) as pool:  # one worker per store, so each shop sees one request a second
        results = list(pool.map(read, spanish))
    for sid, found in results:
        if found is None:  # could not read it today: keep what we knew, with its old date
            if sid in previous:
                out[sid] = previous[sid]
        elif found:
            out[sid] = {**found, "fecha": today}
            print(sid, found.get("gratis"), found.get("coste"), found.get("fuente"))
    out.update(load_json(ROOT / "scripts" / "envios_extra.json", {}))
    save_json(DATA / "envios.json", {"tiendas": out})
    print(len(out), "tiendas con datos de envío")


if __name__ == "__main__":
    main()
