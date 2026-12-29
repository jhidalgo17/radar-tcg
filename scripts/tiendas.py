"""Store map robot: builds docs/data/tiendas.json from OpenStreetMap plus the curated list.

- OpenStreetMap (Overpass API, ODbL licence): game, hobby, comic, anime and collector shops in
  Spain, shops whose name mentions TCG/cards/Pokémon, and big chains known to sell Pokémon TCG.
- scripts/tiendas_extra.json: verified details that OSM does not have (Pokémon tournaments,
  Championship Points, website). Each entry keeps its source.
"""
import datetime as dt
import json
import re
import time

import requests

from common import CONFIG, DATA, ROOT, load_json, save_json, strip_accents

OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter",
            "https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
HEAD = '[out:json][timeout:300];area["ISO3166-1"="ES"][admin_level=2]->.es;'
QUERIES = [
    # specialised shop types (cheap: tag match only)
    'nwr["shop"~"^(games|hobby|anime|collector|comic|trade_cards|video_games)$"](area.es);',
    # general shops whose name points to cards, comics or manga
    'nwr["shop"~"^(toys|books|gift|variety_store|second_hand|stationery|kiosk|electronics)$"]'
    '["name"~"tcg|pok[eé]mon|cartas|cards?|magic|juegos|jocs|games?|geek|frikis?|freak|otaku|c[oó]mics?|manga|norma|dados",i](area.es);',
    # any kind of shop whose name is clearly about cards, geek culture or board games
    'nwr["shop"]["name"~"geek|tcg|pok[eé]mon|frikis?|freak|otaku|jocs de taula|juegos de mesa|cartas coleccionables",i](area.es);',
    # chains known to sell Pokémon TCG
    'nwr["brand"~"^(GAME|Fnac|El Corte Ingl[eé]s|Toys R Us|Juguettos|Abacus|Norma C[oó]mics)$",i](area.es);'
    'nwr["shop"="hypermarket"]["name"~"^Carrefour",i](area.es);',
]
QUERY = HEAD + "(" + "".join(QUERIES) + ");out center tags;"  # kept for reference/tests
CHAINS = re.compile(r"^(game|fnac|el corte ingles|toys ?r ?us|juguettos|abacus|carrefour|norma comics)$")
SPECIALISED_SHOPS = {"games", "hobby", "anime", "collector", "comic", "trade_cards"}
TCG_NAME = re.compile(r"tcg|pokemon|cartas|card|magic|juegos de mesa|jocs de taula|friki|freak|otaku|manga|comic")


NOT_TCG = re.compile(r"informatic|inform[aà]tica|ordenador|movil|mobile|telefon|reparac|tech|skin|\bsat\b|filatel|numism|monedas|sellos|antiguedades|antiques|militar|modelismo ferroviario|tren(es)? |patos|duck")


def classify(tags):
    """Return the store category, or None if the shop is clearly not a card/game shop."""
    name = strip_accents(tags.get("name", ""))
    if NOT_TCG.search(name):
        return None
    if tags.get("shop") == "collector" and not TCG_NAME.search(name):
        return None
    brand = strip_accents(tags.get("brand", "") or name)
    shop = tags.get("shop", "")
    if CHAINS.match(brand.replace('"', "").strip()) or CHAINS.match(name):
        return "cadena"
    if shop in SPECIALISED_SHOPS or TCG_NAME.search(name):
        return "especializada"
    return "otra"


def address(tags):
    parts = [tags.get("addr:street", ""), tags.get("addr:housenumber", "")]
    street = " ".join(p for p in parts if p).strip()
    city = tags.get("addr:city", "")
    return ", ".join(p for p in (street, tags.get("addr:postcode", ""), city) if p)


def run_query(body, headers):
    q = HEAD + "(" + body + ");out center tags;"
    for url in OVERPASS:
        try:
            r = requests.post(url, data={"data": q}, timeout=330, headers=headers)
            if r.status_code == 200 and r.text.lstrip().startswith("{"):
                data = r.json()
                if "remark" in data and not data.get("elements"):
                    print("overpass", url, data["remark"][:120])
                    continue
                return data.get("elements", [])
            print("overpass", url, r.status_code, r.text[:120].replace("\\n", " "))
        except requests.RequestException as exc:
            print("overpass", url, exc)
    return None


def fetch_osm():
    headers = {"User-Agent": f"RadarTCG/0.1 (+https://github.com/{CONFIG['owner']}/{CONFIG['repo']})",
               "Accept": "application/json, */*", "Referer": f"https://{CONFIG['owner']}.github.io/{CONFIG['repo']}/"}
    elements = []
    for body in QUERIES:
        part = run_query(body, headers)
        if part is None:
            time.sleep(30)
            part = run_query(body, headers)
        if part is None:
            return None
        print("overpass:", len(part), "elementos")
        elements += part
        time.sleep(5)
    return elements


def geocode(query):
    time.sleep(1.1)  # Nominatim usage policy: max 1 request per second
    r = requests.get("https://nominatim.openstreetmap.org/search",
                     params={"q": query, "format": "json", "limit": 1, "countrycodes": "es"},
                     headers={"User-Agent": CONFIG["user_agent"]}, timeout=30)
    hits = r.json() if r.status_code == 200 else []
    return (float(hits[0]["lat"]), float(hits[0]["lon"])) if hits else None


def dedupe(stores):
    """Drop entries with the same name within ~150 m (OSM often has a node and a building)."""
    kept = []
    for s in stores:
        key = re.sub(r"[^a-z0-9]", "", strip_accents(s["nombre"]))
        if any(re.sub(r"[^a-z0-9]", "", strip_accents(k["nombre"])) == key
               and abs(k["lat"] - s["lat"]) < 0.0014 and abs(k["lon"] - s["lon"]) < 0.0018 for k in kept):
            continue
        kept.append(s)
    return kept


def _words(name):
    skip = {"the", "tcg", "games", "juegos", "tienda", "jocs", "store", "comics", "cards", "del", "de", "la", "el"}
    return {w for w in re.findall(r"[a-z0-9]+", strip_accents(name)) if w not in skip and len(w) > 2}


def find_store(stores, ex):
    """The entry of the map that a curated record describes, or None."""
    if ex.get("osm_id") in stores:
        return stores[ex["osm_id"]]
    want, city = strip_accents(ex.get("nombre", "")), strip_accents(ex.get("ciudad", ""))
    if ex.get("lat"):
        # with coordinates: the same full name in the same town, or a shared word next door
        def same(s):
            dlat, dlon = abs(s["lat"] - ex["lat"]), abs(s["lon"] - ex["lon"])
            if re.sub(r"\W", "", strip_accents(s["nombre"])) == re.sub(r"\W", "", want):
                return dlat < 0.012 and dlon < 0.016
            return dlat < 0.0018 and dlon < 0.0024 and _words(s["nombre"]) & _words(ex.get("nombre", ""))
        near = [s for s in stores.values() if same(s)]
        return min(near, key=lambda s: abs(s["lat"] - ex["lat"]) + abs(s["lon"] - ex["lon"]), default=None)
    if not want:
        return None
    for s in stores.values():
        addr = strip_accents(s["direccion"])
        if want in strip_accents(s["nombre"]) and (not city or not addr or city in addr):
            return s
    return None


def apply_extras(stores, extras, locate=geocode):
    """Merge the curated records (tournaments, official leagues, CP) into the stores, by id."""
    for ex in extras:
        target = find_store(stores, ex)
        if not target:
            coords = (ex["lat"], ex["lon"]) if ex.get("lat") else locate(ex["direccion"])
            if not coords:
                print("sin coordenadas:", ex.get("nombre"))
                continue
            sid = "extra-" + re.sub(r"[^a-z0-9]+", "-", strip_accents(ex["nombre"])).strip("-")
            target = stores.setdefault(sid, {"id": sid, "nombre": ex["nombre"], "lat": coords[0], "lon": coords[1],
                                             "categoria": "especializada", "direccion": ex.get("direccion", ""),
                                             "web": "", "horario": "", "fuente": "lista", "torneos": {}, "cp": None})
        target["categoria"] = ex.get("categoria", target["categoria"])
        target["web"] = ex.get("web") or target["web"]
        target["direccion"] = target["direccion"] or ex.get("direccion", "")
        target["torneos"] = {**target.get("torneos", {}), **ex.get("torneos", {})}
        if ex.get("cp") is not None:
            target["cp"] = ex["cp"]
        if ex.get("liga"):
            target["liga"] = True
        target["vende_tcg"] = ex.get("vende_tcg", True)
        target["verificado"] = ex.get("fuente_info", "")
        if ex.get("recogida"):
            target["recogida"] = ex["recogida"]
    return stores


def main():
    previous = load_json(DATA / "tiendas.json", {})
    elements = fetch_osm()
    stores = {}
    if elements is None:
        print("Overpass no responde: se mantienen las tiendas anteriores")
        stores = {s["id"]: s for s in previous.get("tiendas", []) if s.get("fuente") == "osm"}
    else:
        for el in elements:
            tags = el.get("tags", {})
            if not tags.get("name"):
                continue
            lat = el.get("lat") or el.get("center", {}).get("lat")
            lon = el.get("lon") or el.get("center", {}).get("lon")
            if lat is None:
                continue
            category = classify(tags)
            if category is None:
                continue
            sid = f"osm-{el['type'][0]}{el['id']}"
            stores[sid] = {
                "id": sid, "nombre": tags["name"], "lat": round(lat, 6), "lon": round(lon, 6),
                "categoria": category, "direccion": address(tags),
                "web": tags.get("website") or tags.get("contact:website") or "",
                "horario": tags.get("opening_hours", ""), "fuente": "osm",
                "torneos": {}, "cp": None,
            }

    apply_extras(stores, load_json(ROOT / "scripts" / "tiendas_extra.json", []))

    out = dedupe(sorted(stores.values(), key=lambda s: (not s["torneos"], s["nombre"].lower())))
    out.sort(key=lambda s: s["nombre"].lower())
    save_json(DATA / "tiendas.json", {
        "actualizado": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "licencia": "Datos de tiendas © colaboradores de OpenStreetMap (ODbL)",
        "tiendas": out,
    })
    print(len(out), "tiendas;", sum(1 for s in out if s["torneos"]), "con torneos verificados")


if __name__ == "__main__":
    main()
