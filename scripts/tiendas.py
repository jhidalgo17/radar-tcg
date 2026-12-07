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
QUERY = r"""
[out:json][timeout:180];
area["ISO3166-1"="ES"][admin_level=2]->.es;
(
  nwr["shop"~"^(games|hobby|anime|collector|comic|trade_cards)$"](area.es);
  nwr["shop"="books"]["name"~"c[oó]mic|manga|norma",i](area.es);
  nwr["shop"]["name"~"tcg|pok[eé]mon|cartas|card|magic|juegos de mesa|frikis?|otaku",i](area.es);
  nwr["shop"="video_games"](area.es);
  nwr["brand"~"^(GAME|Fnac|El Corte Ingl[eé]s|Toys ?\"?R\"? ?Us|Juguettos|Abacus|Norma C[oó]mics)$",i](area.es);
  nwr["shop"~"^(hypermarket|supermarket)$"]["name"~"^Carrefour$"](area.es);
);
out center tags;
"""
CHAINS = re.compile(r"^(game|fnac|el corte ingles|toys ?r ?us|juguettos|abacus|carrefour|norma comics)$")
SPECIALISED_SHOPS = {"games", "hobby", "anime", "collector", "comic", "trade_cards"}
TCG_NAME = re.compile(r"tcg|pokemon|cartas|card|magic|juegos de mesa|friki|otaku|manga|comic")


def classify(tags):
    name = strip_accents(tags.get("name", ""))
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


def fetch_osm():
    headers = {"User-Agent": f"RadarTCG/0.1 (+https://github.com/{CONFIG['owner']}/{CONFIG['repo']})",
               "Accept": "application/json, */*", "Referer": f"https://{CONFIG['owner']}.github.io/{CONFIG['repo']}/"}
    for attempt in range(2):
        for url in OVERPASS:
            try:
                r = requests.post(url, data={"data": QUERY}, timeout=240, headers=headers)
                if r.status_code == 200 and r.text.lstrip().startswith("{"):
                    return r.json().get("elements", [])
                print("overpass", url, r.status_code, r.text[:120].replace("\n", " "))
            except requests.RequestException as exc:
                print("overpass", url, exc)
        time.sleep(30)
    return None


def geocode(query):
    time.sleep(1.1)  # Nominatim usage policy: max 1 request per second
    r = requests.get("https://nominatim.openstreetmap.org/search",
                     params={"q": query, "format": "json", "limit": 1, "countrycodes": "es"},
                     headers={"User-Agent": CONFIG["user_agent"]}, timeout=30)
    hits = r.json() if r.status_code == 200 else []
    return (float(hits[0]["lat"]), float(hits[0]["lon"])) if hits else None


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
            sid = f"osm-{el['type'][0]}{el['id']}"
            stores[sid] = {
                "id": sid, "nombre": tags["name"], "lat": round(lat, 6), "lon": round(lon, 6),
                "categoria": classify(tags), "direccion": address(tags),
                "web": tags.get("website") or tags.get("contact:website") or "",
                "horario": tags.get("opening_hours", ""), "fuente": "osm",
                "torneos": {}, "cp": None,
            }

    extras = load_json(ROOT / "scripts" / "tiendas_extra.json", [])
    for ex in extras:
        target = stores.get(ex.get("osm_id", ""))
        if not target and ex.get("nombre"):
            want = strip_accents(ex["nombre"])
            city = strip_accents(ex.get("ciudad", ""))
            for s in stores.values():
                addr = strip_accents(s["direccion"])
                if want in strip_accents(s["nombre"]) and (not city or not addr or city in addr):
                    target = s
                    break
        if not target:
            coords = (ex.get("lat"), ex.get("lon")) if ex.get("lat") else geocode(ex["direccion"])
            if not coords:
                print("sin coordenadas:", ex.get("nombre"))
                continue
            sid = "extra-" + re.sub(r"[^a-z0-9]+", "-", strip_accents(ex["nombre"]))
            target = stores.setdefault(sid, {"id": sid, "nombre": ex["nombre"], "lat": coords[0], "lon": coords[1],
                                             "categoria": "especializada", "direccion": ex.get("direccion", ""),
                                             "web": "", "horario": "", "fuente": "lista", "torneos": {}, "cp": None})
        target["categoria"] = ex.get("categoria", target["categoria"])
        target["web"] = ex.get("web") or target["web"]
        target["direccion"] = target["direccion"] or ex.get("direccion", "")
        target["torneos"] = {**target.get("torneos", {}), **ex.get("torneos", {})}
        if ex.get("cp") is not None:
            target["cp"] = ex["cp"]
        target["vende_tcg"] = ex.get("vende_tcg", True)
        target["verificado"] = ex.get("fuente_info", "")

    out = sorted(stores.values(), key=lambda s: s["nombre"].lower())
    save_json(DATA / "tiendas.json", {
        "actualizado": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "licencia": "Datos de tiendas © colaboradores de OpenStreetMap (ODbL)",
        "tiendas": out,
    })
    print(len(out), "tiendas;", sum(1 for s in out if s["torneos"]), "con torneos verificados")


if __name__ == "__main__":
    main()
