"""Alert robot: sends a push notification (ntfy.sh) when an alert from a GitHub issue is met.

Alerts are issues labelled "alerta" opened by the repo owner with the "Nueva alerta" form
(the web pre-fills it). The ntfy topic lives in the NTFY_TOPIC secret, never in the repo.
"""
import os
import re

import requests

from common import CONFIG, DATA, load_json, save_json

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


def main():
    token = os.environ.get("GITHUB_TOKEN")
    topic = os.environ.get("NTFY_TOPIC")
    if not topic:
        print("Sin NTFY_TOPIC: no se envían avisos")
        return
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    r = requests.get(f"{API}/issues", params={"labels": "alerta", "state": "open", "per_page": 100},
                     headers=headers, timeout=30)
    r.raise_for_status()
    alerts = [parse_alert(i) for i in r.json()
              if i.get("user", {}).get("login", "").lower() == CONFIG["owner"].lower() and "pull_request" not in i]

    groups = {g["key"]: g for g in load_json(DATA / "precios.json", {}).get("grupos", [])}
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
        requests.post(f"https://ntfy.sh/{topic}", data=msg.encode("utf-8"), timeout=20, headers={
            "Title": "Radar TCG", "Tags": "bell", "Click": top["url"]})
        state["precio"] = group["best"]
        print("aviso enviado:", alert["numero"], msg)
    save_json(DATA / "avisos.json", sent)


if __name__ == "__main__":
    main()
