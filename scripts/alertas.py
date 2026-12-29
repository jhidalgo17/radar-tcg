"""Alert robot.

1. Feed: every new listing, restock and price drop found by precios.py goes to the configured
   channels (Telegram, Discord, ntfy), filtered by language and excluded words (config "avisos").
2. Personal alerts: issues labelled "alerta" opened by the repo owner with the "Nueva alerta" form
   (the web pre-fills it): a price limit and/or restock for one product.
Channel secrets never live in the repo (see notify.py).
"""
import datetime as dt
import os
import re

import requests

import notify
from common import CONFIG, DATA, load_json, save_json, strip_accents

API = f"https://api.github.com/repos/{CONFIG['owner']}/{CONFIG['repo']}"


def field(body, title):
    m = re.search(rf"###\s*{title}[^\n]*\n+(.+?)(?=\n###|\Z)", body or "", re.S | re.I)
    value = m.group(1).strip() if m else ""
    return "" if value == "_No response_" else value


def parse_alert(issue):
    body = issue.get("body") or ""
    key = field(body, "Clave del producto")
    price = field(body, "Precio máximo")
    kind = field(body, "Avisar de") or "Bajada de precio y reposición"
    try:
        max_price = float(price.replace("€", "").replace(",", ".").strip()) if price else None
    except ValueError:
        max_price = None
    return {"numero": issue["number"], "key": key, "max": max_price, "tipo": kind.lower(),
            "titulo": issue.get("title", "")}


def due(alert, group, state):
    """Return the message to send for this alert, or None. `state` is this alert's saved state."""
    best = group.get("best")
    was_available = state.get("disponible")
    wants_restock = "reposici" in alert["tipo"]
    wants_price = "bajada" in alert["tipo"] or "precio" in alert["tipo"]
    # Older subscriptions requested restocks regardless of price.
    capped = "dentro del límite" in alert["tipo"]
    if best is None or (capped and alert["max"] is not None and best > alert["max"]):
        return None
    if wants_restock and was_available is False:
        return f"{group['name']} vuelve a estar disponible: {best:.2f} €"
    last = state.get("precio")
    if wants_price and alert["max"] is not None and best <= alert["max"] and (last is None or best < last):
        return f"{group['name']}: {best:.2f} € (tu límite: {alert['max']:.2f} €)"
    return None


def event_for(group, offer, kind, sets, stores, **extra):
    set_info = sets.get(group.get("set") or "", {})
    set_name = (set_info.get("es") if group["lang"] in ("es", "lat") else None) or set_info.get("en") or set_info.get("es")
    return {"tipo": kind, "key": group.get("key"), "nombre": group["name"], "precio": offer["price"], "url": offer["url"],
            "imagen": offer.get("image") or set_info.get("logo_es") or set_info.get("logo_en"),
            "tienda_nombre": stores.get(offer["store"], {}).get("nombre", offer["store"]),
            "lang": group["lang"], "set_nombre": set_name, **extra}


def feed_events(precios, cambios):
    cfg = CONFIG.get("avisos", {})
    langs = set(cfg.get("idiomas") or [])
    excl = [strip_accents(w) for w in cfg.get("excluir", [])]
    groups = {g["key"]: g for g in precios.get("grupos", [])}
    out = []
    for c in cambios.get("cambios", [])[:cambios.get("ultimos", 0)]:
        g = groups.get(c["key"])
        if not g or (langs and g["lang"] not in langs):
            continue
        if c["tipo"] == "nuevo" and not c.get("disponible"):
            continue  # listed but not buyable yet: wait for the restock event
        if any(w in strip_accents(g["name"]) for w in excl):
            continue
        offer = next((o for o in g["offers"] if o["url"] == c.get("url")), None)
        if not offer:
            continue
        extra = {"antes": c["antes"]} if c.get("antes") else {}
        out.append(event_for(g, offer, c["tipo"], precios.get("sets", {}), precios.get("tiendas", {}), **extra))
    return out


PRIORITY = {"reposicion": 0, "nuevo": 1, "bajada": 2}


def quiet(events, groups, state, now):
    """Cut the channel noise: one message per product, only for (nearly) the best price, and no repeats.

    `state` remembers what was last sent for each product; it is announced again within `repetir_horas`
    only if it is cheaper by at least the minimum drop.
    """
    cfg = CONFIG.get("avisos", {})
    drop = cfg.get("bajada_minima_pct", 5) / 100
    window = dt.timedelta(hours=cfg.get("repetir_horas", 72))
    for key in [k for k, v in state.items() if now - dt.datetime.fromisoformat(v["fecha"]) > window]:
        del state[key]
    best_of_run = {}
    for ev in events:
        best = groups[ev["key"]].get("best")
        if best is not None and ev["precio"] > best * (1 + drop):
            continue  # another store already sells it clearly cheaper: not news
        if ev["key"] not in best_of_run or ev["precio"] < best_of_run[ev["key"]]["precio"]:
            best_of_run[ev["key"]] = ev
    out = []
    for key, ev in best_of_run.items():
        if key in state and ev["precio"] > state[key]["precio"] * (1 - drop):
            continue
        state[key] = {"precio": ev["precio"], "fecha": now.isoformat()}
        out.append(ev)
    return sorted(out, key=lambda e: PRIORITY.get(e["tipo"], 3))


def main():
    active = notify.channels()
    if not any(active.values()):
        print("Sin canales configurados (TELEGRAM_TOKEN/TELEGRAM_CHAT_ID, DISCORD_WEBHOOK o NTFY_TOPIC)")
        return
    precios = load_json(DATA / "precios.json", {})
    cambios = load_json(DATA / "cambios.json", {})
    if os.environ.get("PRUEBA_AVISO") == "true":
        notify.send_text("✅ Radar TCG conectado. Aquí llegarán productos nuevos, reposiciones y bajadas de precio.")
        sample = next((g for g in precios.get("grupos", []) if g["lang"] == "es" and len(g["offers"]) > 1
                       and any(o.get("available") for o in g["offers"])), None)
        if sample:
            offer = min((o for o in sample["offers"] if o.get("available")), key=lambda o: o["price"])
            notify.send(event_for(sample, offer, "reposicion", precios.get("sets", {}), precios.get("tiendas", {})))
        print("Mensaje de prueba enviado")
    limit = CONFIG.get("avisos", {}).get("max_mensajes", 25)

    groups = {g["key"]: g for g in precios.get("grupos", [])}
    sent = load_json(DATA / "avisos.json", {})
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    events = quiet(feed_events(precios, cambios), groups, sent.setdefault("canal", {}), now)
    for ev in events[:limit]:
        notify.send(ev)
    if len(events) > limit:
        notify.send_text(f"Radar TCG: {len(events) - limit} cambios más. Míralos en "
                         f"https://{CONFIG['owner']}.github.io/{CONFIG['repo']}/#alertas")
    save_json(DATA / "avisos.json", sent)
    print(len(events), "avisos del canal general")

    token = os.environ.get("GITHUB_TOKEN")
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    r = requests.get(f"{API}/issues", params={"labels": "alerta", "state": "open", "per_page": 100},
                     headers=headers, timeout=30)
    r.raise_for_status()
    alerts = [parse_alert(i) for i in r.json()
              if i.get("user", {}).get("login", "").lower() == CONFIG["owner"].lower() and "pull_request" not in i]
    for current in precios.get("grupos", []):
        for alias in current.get("aliases", []):
            groups.setdefault(alias, current)
    for alert in alerts:
        group = groups.get(alert["key"])
        if not group:
            continue
        state = sent.setdefault(str(alert["numero"]), {})
        msg = due(alert, group, state)
        state["disponible"] = group.get("best") is not None
        if not msg:
            continue
        top = next(o for o in group["offers"] if o["available"] and not o.get("priceReview")
                   and o["price"] == group["best"])
        notify.send(event_for(group, top, "alerta", precios.get("sets", {}), precios.get("tiendas", {}), extra=msg))
        state["precio"] = group["best"]
        print("aviso enviado:", alert["numero"], msg)
    save_json(DATA / "avisos.json", sent)


if __name__ == "__main__":
    main()
