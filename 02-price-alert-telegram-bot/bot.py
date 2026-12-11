"""
Crypto Price Alert Telegram Bot — ready-to-deploy demo.

A Telegram bot that watches crypto prices (via the free CoinGecko API) and
sends an alert when a coin crosses the user's threshold. Persistent storage
on SQLite, fully async, single-file and easy to read.

Bot commands:
    /watch  btc above 100000   — add an alert
    /list                       — show my alerts
    /unwatch 1                  — remove alert #1
    /price btc                  — current price

Setup:
    1. create a bot with @BotFather, copy the token
    2. cp .env.example .env   (put the token inside)
    3. pip install -r requirements.txt
    4. python bot.py
"""

from __future__ import annotations

import asyncio
import logging
import os
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass

import requests
from dotenv import load_dotenv
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
)

load_dotenv()

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
DB_PATH = os.getenv("DB_PATH", "alerts.db")
CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL", "60"))  # seconds

COINGECKO_URL = "https://api.coingecko.com/api/v3/simple/price"

log = logging.getLogger("bot")


# ------------------------------------------------------------------ storage
@dataclass
class Alert:
    id: int
    chat_id: int
    coin: str
    direction: str      # "above" | "below"
    threshold: float


@contextmanager
def db():
    """One SQLite session per call: transaction + guaranteed close."""
    conn = sqlite3.connect(DB_PATH)
    try:
        with conn:  # transaction scope (commit / rollback)
            yield conn
    finally:
        conn.close()


def init_db() -> None:
    with db() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS alerts ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " chat_id INTEGER NOT NULL,"
            " coin TEXT NOT NULL,"
            " direction TEXT NOT NULL CHECK (direction IN ('above','below')),"
            " threshold REAL NOT NULL)"
        )


def add_alert(chat_id: int, coin: str, direction: str, threshold: float) -> int:
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO alerts (chat_id, coin, direction, threshold) VALUES (?,?,?,?)",
            (chat_id, coin, direction, threshold),
        )
        return cur.lastrowid


def remove_alert(chat_id: int, alert_id: int) -> bool:
    with db() as conn:
        cur = conn.execute(
            "DELETE FROM alerts WHERE id=? AND chat_id=?", (alert_id, chat_id)
        )
        return cur.rowcount > 0


def all_alerts() -> list[Alert]:
    with db() as conn:
        rows = conn.execute(
            "SELECT id, chat_id, coin, direction, threshold FROM alerts"
        ).fetchall()
    return [Alert(*row) for row in rows]


# ------------------------------------------------------------------ pricing
def fetch_prices(coins: set[str]) -> dict[str, float]:
    """Return {coin: usd_price} for the given coin ids."""
    if not coins:
        return {}
    resp = requests.get(
        COINGECKO_URL,
        params={"ids": ",".join(coins), "vs_currencies": "usd"},
        timeout=10,
    )
    resp.raise_for_status()
    return {coin: data["usd"] for coin, data in resp.json().items() if "usd" in data}


# --------------------------------------------------------------- handlers
async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "📊 *Crypto Price Alert Bot*\n\n"
        "/watch <code>&lt;coin&gt; above|below &lt;price&gt;</code> — add alert\n"
        "/list — my alerts\n"
        "/unwatch <code>&lt;id&gt;</code> — remove alert\n"
        "/price <code>&lt;coin&gt;</code> — current price\n\n"
        "Example: <code>/watch bitcoin above 100000</code>",
        parse_mode=ParseMode.HTML,
    )


async def cmd_watch(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        coin, direction, threshold = (
            context.args[0].lower(),
            context.args[1].lower(),
            float(context.args[2]),
        )
        if direction not in ("above", "below"):
            raise ValueError
    except (IndexError, ValueError):
        await update.message.reply_text("Usage: /watch <coin> above|below <price>")
        return

    # Validate the coin before storing the alert.
    try:
        price = fetch_prices({coin}).get(coin)
    except requests.RequestException:
        await update.message.reply_text("Price API unreachable, try again later.")
        return
    if price is None:
        await update.message.reply_text(f"Unknown coin id: {coin} (try 'bitcoin', 'ethereum', …)")
        return

    alert_id = add_alert(update.effective_chat.id, coin, direction, threshold)
    await update.message.reply_text(
        f"✅ Alert #{alert_id} saved: {coin} {direction} ${threshold:,.2f}\n"
        f"Current price: ${price:,.2f}"
    )


async def cmd_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    rows = [a for a in all_alerts() if a.chat_id == chat_id]
    if not rows:
        await update.message.reply_text("No alerts yet — add one with /watch")
        return
    lines = [f"#{a.id}: {a.coin} {a.direction} ${a.threshold:,.2f}" for a in rows]
    await update.message.reply_text("Your alerts:\n" + "\n".join(lines))


async def cmd_unwatch(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        alert_id = int(context.args[0])
    except (IndexError, ValueError):
        await update.message.reply_text("Usage: /unwatch <id>")
        return
    if remove_alert(update.effective_chat.id, alert_id):
        await update.message.reply_text(f"Alert #{alert_id} removed.")
    else:
        await update.message.reply_text("No such alert.")


async def cmd_price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        coin = context.args[0].lower()
    except IndexError:
        await update.message.reply_text("Usage: /price <coin>")
        return
    try:
        price = fetch_prices({coin}).get(coin)
    except requests.RequestException:
        await update.message.reply_text("Price API unreachable, try again later.")
        return
    if price is None:
        await update.message.reply_text(f"Unknown coin id: {coin}")
        return
    await update.message.reply_text(f"{coin}: ${price:,.2f}")


# ------------------------------------------------- background price checks
async def check_alerts(app: Application) -> None:
    """Runs forever: fetch prices, fire matching alerts, delete them."""
    while True:
        try:
            alerts = all_alerts()
            if alerts:
                prices = fetch_prices({a.coin for a in alerts})
                for alert in alerts:
                    price = prices.get(alert.coin)
                    if price is None:
                        continue
                    hit = (
                        (alert.direction == "above" and price >= alert.threshold)
                        or (alert.direction == "below" and price <= alert.threshold)
                    )
                    if hit:
                        await app.bot.send_message(
                            alert.chat_id,
                            f"🔔 {alert.coin} is {alert.direction} "
                            f"${alert.threshold:,.2f} — now ${price:,.2f}",
                        )
                        remove_alert(alert.chat_id, alert.id)
        except Exception:  # keep the loop alive no matter what
            log.exception("alert check failed")
        await asyncio.sleep(CHECK_INTERVAL)


async def post_init(app: Application) -> None:
    app.create_task(check_alerts(app))


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
    )
    if not BOT_TOKEN:
        log.error("BOT_TOKEN is not set — copy .env.example to .env "
                  "and paste your @BotFather token")
        return
    init_db()
    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .build()
    )
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("start", cmd_help))
    app.add_handler(CommandHandler("watch", cmd_watch))
    app.add_handler(CommandHandler("list", cmd_list))
    app.add_handler(CommandHandler("unwatch", cmd_unwatch))
    app.add_handler(CommandHandler("price", cmd_price))
    log.info("bot is starting")
    app.run_polling()


if __name__ == "__main__":
    main()
