"""
TradingView Webhook → Discord + Telegram Alert Bot
===================================================
Setup:
  pip install flask requests python-dotenv

Run:
  python bot.py

Then expose with ngrok:
  ngrok http 5000
  Use the HTTPS URL as your TradingView webhook URL.
"""

import os
import json
import requests
from flask import Flask, request, jsonify
from dotenv import load_dotenv
from datetime import datetime

load_dotenv()

app = Flask(__name__)

# ── Config (set in .env) ──────────────────────────────────────────────────────
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "")
TELEGRAM_BOT_TOKEN  = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID    = os.getenv("TELEGRAM_CHAT_ID", "")
WEBHOOK_SECRET      = os.getenv("WEBHOOK_SECRET", "")   # optional passphrase


# ── Helpers ───────────────────────────────────────────────────────────────────

def parse_signal(data: dict) -> dict:
    """
    Normalise the payload from TradingView into a clean signal dict.

    TradingView Pine Script example (paste in Alert → Message box):
    {
      "ticker":    "{{ticker}}",
      "exchange":  "{{exchange}}",
      "interval":  "{{interval}}",
      "signal":    "bullish",          ← or "bearish"
      "pattern":   "swing high broken",
      "price":     {{close}},
      "secret":    "YOUR_SECRET"
    }
    """
    return {
        "ticker":   data.get("ticker",   "UNKNOWN").upper(),
        "exchange": data.get("exchange", ""),
        "interval": data.get("interval", ""),
        "signal":   data.get("signal",   "").lower(),   # "bullish" | "bearish"
        "pattern":  data.get("pattern",  ""),
        "price":    data.get("price",    ""),
        "time":     datetime.now().strftime("%H:%M:%S"),
    }


def build_message(s: dict) -> str:
    direction = "🟢 BULLISH" if "bull" in s["signal"] else "🔴 BEARISH"
    parts = [
        f"**{s['ticker']}**  {direction}",
        f"📐 Pattern : {s['pattern']}",
    ]
    if s["price"]:
        parts.append(f"💰 Price   : {s['price']}")
    if s["interval"]:
        parts.append(f"⏱ TF      : {s['interval']}")
    parts.append(f"🕐 Time    : {s['time']}")
    if s["exchange"]:
        parts.append(f"🏦 Exchange: {s['exchange']}")
    return "\n".join(parts)


# ── Senders ───────────────────────────────────────────────────────────────────

def send_discord(message: str):
    if not DISCORD_WEBHOOK_URL:
        print("[Discord] No webhook URL configured – skipping.")
        return
    color = 0x00C853 if "BULLISH" in message else 0xFF1744
    payload = {
        "embeds": [{
            "title":       "📡 Intraday Alert",
            "description": message,
            "color":       color,
            "footer":      {"text": "tradeBot • intraday-screener"},
        }]
    }
    r = requests.post(DISCORD_WEBHOOK_URL, json=payload, timeout=10)
    print(f"[Discord] status={r.status_code}")


def send_telegram(message: str):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("[Telegram] Token / chat-id not configured – skipping.")
        return
    # Strip Discord markdown; Telegram uses plain text or HTML
    plain = message.replace("**", "").replace("__", "")
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id":    TELEGRAM_CHAT_ID,
        "text":       f"📡 <b>Intraday Alert</b>\n\n{plain}",
        "parse_mode": "HTML",
    }
    r = requests.post(url, json=payload, timeout=10)
    print(f"[Telegram] status={r.status_code}")


# ── Route ─────────────────────────────────────────────────────────────────────

import threading

@app.route("/webhook", methods=["POST"])
def webhook():
    try:
        data = request.get_json(force=True)
    except Exception:
        return jsonify({"error": "invalid JSON"}), 400

    if WEBHOOK_SECRET and data.get("secret") != WEBHOOK_SECRET:
        return jsonify({"error": "unauthorized"}), 403

    signal  = parse_signal(data)
    message = build_message(signal)
    print(f"\n[Alert] {message}\n")

    # Reply to TradingView immediately
    # Send Discord + Telegram in background thread
    def send_alerts():
        send_discord(message)
        send_telegram(message)

    threading.Thread(target=send_alerts, daemon=True).start()

    return jsonify({"status": "ok", "ticker": signal["ticker"]}), 200


# ── Entry ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("🚀 Alert bot running on http://0.0.0.0:5000")
    print("   Webhook endpoint: POST /webhook")
    app.run(host="0.0.0.0", port=5000, debug=False)
