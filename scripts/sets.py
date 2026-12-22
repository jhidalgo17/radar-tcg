"""Builds docs/data/sets.json from TCGdex (free, open API): set names in Spanish, English and
Japanese, series, logos and symbols. Used to tag every product with its set and series.
"""
import time

import requests

from common import CONFIG, DATA, load_json, save_json

API = "https://api.tcgdex.net/v2"
SKIP_SERIES = {"tcgp", "pop", "mc", "misc", "tk", "jumbo"}  # TCG Pocket, POP, McDonald's, trainer kits…


def get(path):
    time.sleep(0.3)
    r = requests.get(f"{API}{path}", timeout=30, headers={"User-Agent": CONFIG["user_agent"]})
    r.raise_for_status()
    return r.json()


def add_codes(sets, previous, fetch=get):
    """Deck lists name sets by their printed code (OBF, TWM…): only the set detail has it."""
    known = {s["id"]: s["abbr"] for s in previous if s.get("abbr")}
    for s in sets:
        if s["serie"] == "ja":
            continue
        if s["id"] not in known:
            try:
                detail = fetch(f"/en/sets/{s['id']}")
            except requests.RequestException:
                continue
            codes = [(detail.get("abbreviation") or {}).get("official"), detail.get("tcgOnline")]
            known[s["id"]] = [c for c in dict.fromkeys(codes) if c]
        if known[s["id"]]:
            s["abbr"] = known[s["id"]]


def main():
    previous = load_json(DATA / "sets.json", {"sets": []})
    try:
        series_en = get("/en/series")
    except requests.RequestException as exc:
        print("TCGdex no responde, se mantienen los sets anteriores:", exc)
        return
    sets, order = {}, 0
    for serie in series_en:
        sid = serie["id"]
        if sid.lower() in SKIP_SERIES:
            continue
        detail = {}
        for lang in ("en", "es"):
            try:
                detail[lang] = get(f"/{lang}/series/{sid}")
            except requests.RequestException:
                detail[lang] = {}
        for s in detail["en"].get("sets", []):
            order += 1
            sets[s["id"]] = {"id": s["id"], "en": s["name"], "es": None, "ja": None, "serie": sid,
                             "serie_en": detail["en"].get("name"), "serie_es": detail["es"].get("name"),
                             "logo": s.get("logo"), "logo_es": None, "symbol": s.get("symbol"), "order": order,
                             "release": detail["en"].get("releaseDate")}
        for s in detail["es"].get("sets", []):
            entry = sets.setdefault(s["id"], {"id": s["id"], "en": None, "es": None, "ja": None, "serie": sid,
                                              "serie_en": detail["en"].get("name"), "serie_es": detail["es"].get("name"),
                                              "logo": None, "logo_es": None, "symbol": s.get("symbol"),
                                              "order": (order := order + 1), "release": None})
            entry["es"] = s["name"]
            entry["logo_es"] = s.get("logo")
            entry["symbol"] = entry["symbol"] or s.get("symbol")
    try:
        for s in get("/ja/sets"):
            order += 1
            entry = sets.setdefault(s["id"], {"id": s["id"], "en": None, "es": None, "ja": None, "serie": "ja",
                                              "serie_en": "Japan", "serie_es": "Japón", "logo": None, "logo_es": None,
                                              "symbol": s.get("symbol"), "order": order, "release": None})
            entry["ja"] = s["name"]
    except requests.RequestException as exc:
        print("sets japoneses no disponibles:", exc)
    out = sorted(sets.values(), key=lambda s: s["order"])
    add_codes(out, previous.get("sets", []))
    if len(out) < len(previous.get("sets", [])) * 0.8:
        print("Respuesta incompleta de TCGdex: se mantienen los sets anteriores")
        return
    save_json(DATA / "sets.json", {"fuente": "TCGdex (tcgdex.dev)", "sets": out})
    print(len(out), "sets")


if __name__ == "__main__":
    main()
