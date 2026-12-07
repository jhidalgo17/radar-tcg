"""Push channels, all free: Telegram bot, Discord webhook and ntfy.

Secrets (GitHub → Settings → Secrets and variables → Actions):
  TELEGRAM_TOKEN + TELEGRAM_CHAT_ID   bot from @BotFather; chat = your user, a group or a channel
  DISCORD_WEBHOOK                     channel → Edit → Integrations → Webhooks → Copy URL
  NTFY_TOPIC                          topic name in the ntfy app
"""
import os

import requests

FLAGS = {"es": "🇪🇸", "en": "🇬🇧", "ja": "🇯🇵", "ko": "🇰🇷", "zh": "🇨🇳", "fr": "🇫🇷", "it": "🇮🇹", "de": "🇩🇪", "pt": "🇵🇹"}
TITLES = {"nuevo": "🆕 Nuevo en tienda", "reposicion": "✅ Vuelve a haber stock", "bajada": "📉 Baja de precio",
          "alerta": "🔔 Tu alerta se cumple"}
COLORS = {"nuevo": 0x2D6CDF, "reposicion": 0x1F8A4C, "bajada": 0xE3350D, "alerta": 0xB26B00}


def channels():
    return {
        "telegram": bool(os.environ.get("TELEGRAM_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID")),
        "discord": bool(os.environ.get("DISCORD_WEBHOOK")),
        "ntfy": bool(os.environ.get("NTFY_TOPIC")),
    }


def text_of(ev):
    price = f"{ev['precio']:.2f} €".replace(".", ",") if ev.get("precio") is not None else "—"
    before = f" (antes {ev['antes']:.2f} €)".replace(".", ",") if ev.get("antes") else ""
    lines = [f"{FLAGS.get(ev.get('lang'), '')} {ev['nombre']}".strip(),
             f"💶 {price}{before} · 🏪 {ev['tienda_nombre']}"]
    if ev.get("set_nombre"):
        lines.append(f"🃏 {ev['set_nombre']}")
    if ev.get("extra"):
        lines.append(ev["extra"])
    return "\n".join(lines)


def send(ev):
    """ev: tipo, nombre, precio, antes?, tienda_nombre, url, imagen?, lang?, set_nombre?, extra?"""
    title = TITLES.get(ev["tipo"], "Radar TCG")
    body = text_of(ev)
    sent = []
    token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat:
        caption = f"<b>{title}</b>\n{escape(body)}"
        markup = {"inline_keyboard": [[{"text": "🛒 Ir a la tienda", "url": ev["url"]}]]}
        api = f"https://api.telegram.org/bot{token}"
        try:
            if ev.get("imagen"):
                r = requests.post(f"{api}/sendPhoto", json={"chat_id": chat, "photo": ev["imagen"], "caption": caption,
                                                            "parse_mode": "HTML", "reply_markup": markup}, timeout=20)
                if r.status_code != 200:  # some image hosts are refused by Telegram: fall back to text
                    r = None
            else:
                r = None
            if r is None:
                requests.post(f"{api}/sendMessage", json={"chat_id": chat, "text": caption, "parse_mode": "HTML",
                                                          "reply_markup": markup, "disable_web_page_preview": False},
                              timeout=20)
            sent.append("telegram")
        except requests.RequestException as exc:
            print("telegram:", exc)
    hook = os.environ.get("DISCORD_WEBHOOK")
    if hook:
        embed = {"title": f"{title}: {ev['nombre']}"[:250], "url": ev["url"], "description": body,
                 "color": COLORS.get(ev["tipo"], 0x888888)}
        if ev.get("imagen"):
            embed["thumbnail"] = {"url": ev["imagen"]}
        try:
            requests.post(hook, json={"username": "Radar TCG", "embeds": [embed]}, timeout=20)
            sent.append("discord")
        except requests.RequestException as exc:
            print("discord:", exc)
    topic = os.environ.get("NTFY_TOPIC")
    if topic:
        headers = {"Title": title.encode("utf-8"), "Click": ev["url"], "Tags": "bell"}
        if ev.get("imagen"):
            headers["Attach"] = ev["imagen"]
        try:
            requests.post(f"https://ntfy.sh/{topic}", data=body.encode("utf-8"), headers=headers, timeout=20)
            sent.append("ntfy")
        except requests.RequestException as exc:
            print("ntfy:", exc)
    return sent


def send_text(text):
    """Plain summary message (used when there are too many events for one run)."""
    token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat, "text": text},
                      timeout=20)
    if os.environ.get("DISCORD_WEBHOOK"):
        requests.post(os.environ["DISCORD_WEBHOOK"], json={"username": "Radar TCG", "content": text}, timeout=20)
    if os.environ.get("NTFY_TOPIC"):
        requests.post(f"https://ntfy.sh/{os.environ['NTFY_TOPIC']}", data=text.encode("utf-8"), timeout=20)


def escape(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
