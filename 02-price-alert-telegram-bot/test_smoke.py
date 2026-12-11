"""
Smoke test for the bot's non-Telegram logic: alert storage and price fetch.

Run with:  python test_smoke.py
Exits non-zero on failure. No Telegram token needed.
"""

from __future__ import annotations

import os
import sqlite3
import sys
import tempfile

import bot

failures: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    status = "ok" if condition else "FAIL"
    print(f"  [{status}] {name}" + (f" — {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def test_storage() -> None:
    print("storage layer:")
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "test.db")
        bot.DB_PATH = db
        bot.init_db()

        id1 = bot.add_alert(111, "bitcoin", "above", 100_000)
        id2 = bot.add_alert(111, "ethereum", "below", 1_500)
        bot.add_alert(222, "bitcoin", "above", 200_000)

        alerts = bot.all_alerts()
        check("init + 3 inserts", len(alerts) == 3)
        check("ids are sequential", id2 == id1 + 1)
        check("fields round-trip",
              alerts[0].coin == "bitcoin" and alerts[0].direction == "above"
              and alerts[0].threshold == 100_000)

        mine = [a for a in alerts if a.chat_id == 111]
        check("per-chat filtering", len(mine) == 2)

        check("removing own alert", bot.remove_alert(111, id1) is True)
        check("cannot remove someone else's alert", bot.remove_alert(222, id2) is False)
        check("alert really gone", len(bot.all_alerts()) == 2)


def test_price_api() -> None:
    print("price api (CoinGecko):")
    try:
        prices = bot.fetch_prices({"bitcoin", "ethereum"})
    except Exception as exc:  # network down should not fail the whole suite
        print(f"  [skip] network unavailable ({exc})")
        return
    check("returns prices for both coins", {"bitcoin", "ethereum"} <= set(prices))
    # CoinGecko returns round numbers as JSON ints (46820, not 46820.0).
    check("prices look sane",
          all(isinstance(p, (int, float)) and p > 0 for p in prices.values()),
          str(prices))
    print(f"       {prices}")


if __name__ == "__main__":
    test_storage()
    test_price_api()
    if failures:
        print(f"\nFAILED: {failures}")
        sys.exit(1)
    print("\nAll smoke tests passed.")
