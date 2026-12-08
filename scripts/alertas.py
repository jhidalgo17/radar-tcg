"""Alert robot.

1. Feed: every new listing, restock and price drop found by precios.py goes to the configured
   channels (Telegram, Discord, ntfy), filtered by language and excluded words (config "avisos").
2. Personal alerts: issues labelled "alerta" opened by the repo owner with the "Nueva alerta" form
   (the web pre-fills it): a price limit and/or restock for one product.
Channel secrets never live in the repo (see notify.py).
"""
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
    if best is None:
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
    return {"tipo": kind, "nombre": group["name"], "precio": offer["price"], "url": offer["url"],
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

    events = feed_events(precios, cambios)
    for ev in events[:limit]:
        notify.send(ev)
    if len(events) > limit:
        notify.send_text(f"Radar TCG: {len(events) - limit} cambios más. Míralos en "
                         f"https://{CONFIG['owner']}.github.io/{CONFIG['repo']}/#alertas")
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
    groups = {g["key"]: g for g in precios.get("grupos", [])}
    sent = load_json(DATA / "avisos.json", {})
    for alert in alerts:
        group = groups.get(alert["key"])
        if not group:
            continue
        state = sent.setdefault(str(alert["numero"]), {})
        msg = due(alert, group, state)
        state["disponible"] = group.get("best") is not None
        if not msg:
            continue
        top = next((o for o in group["offers"] if o["available"]), group["offers"][0])
        notify.send(event_for(group, top, "alerta", precios.get("sets", {}), precios.get("tiendas", {}), extra=msg))
        state["precio"] = group["best"]
        print("aviso enviado:", alert["numero"], msg)
    save_json(DATA / "avisos.json", sent)


if __name__ == "__main__":
    main()
