# смоук-тест хранилища и api, телеграм не нужен: python test_smoke.py

import os
import sys
import tempfile

import bot

failures = []


def check(name, condition, detail=""):
    status = "ok" if condition else "FAIL"
    print(f"  [{status}] {name}" + (f" - {detail}" if detail and not condition else ""))
    if not condition:
        failures.append(name)


def test_storage():
    print("storage:")
    with tempfile.TemporaryDirectory() as tmp:
        bot.DB_PATH = os.path.join(tmp, "test.db")
        bot.init_db()

        id1 = bot.add_alert(111, "bitcoin", "above", 100_000)
        id2 = bot.add_alert(111, "ethereum", "below", 1_500)
        bot.add_alert(222, "bitcoin", "above", 200_000)

        alerts = bot.all_alerts()
        check("3 inserts", len(alerts) == 3)
        check("sequential ids", id2 == id1 + 1)
        check("fields round-trip",
              alerts[0].coin == "bitcoin" and alerts[0].direction == "above"
              and alerts[0].threshold == 100_000)

        mine = [a for a in alerts if a.chat_id == 111]
        check("per-chat filter", len(mine) == 2)

        check("remove own", bot.remove_alert(111, id1) is True)
        check("remove foreign", bot.remove_alert(222, id2) is False)
        check("really gone", len(bot.all_alerts()) == 2)


def test_price_api():
    print("price api:")
    try:
        prices = bot.fetch_prices({"bitcoin", "ethereum"})
    except Exception as exc:
        print(f"  [skip] no network ({exc})")
        return
    check("both coins", {"bitcoin", "ethereum"} <= set(prices))
    # coingecko отдаёт целые числа без .0
    check("prices sane",
          all(isinstance(p, (int, float)) and p > 0 for p in prices.values()),
          str(prices))
    print(f"       {prices}")


if __name__ == "__main__":
    test_storage()
    test_price_api()
    if failures:
        print(f"\nFAILED: {failures}")
        sys.exit(1)
    print("\nok")
