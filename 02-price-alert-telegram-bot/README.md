# 🔔 Crypto Price Alert Telegram Bot (Python)

A production-shaped Telegram bot that watches crypto prices via the free
**CoinGecko API** and sends a private alert the moment a coin crosses the
user's threshold. Persistent storage on **SQLite**, async, single file.

## What it shows
- `python-telegram-bot` v21 (async) with command handlers
- Background job pattern (`post_init` → `create_task`) for periodic checks
- SQLite persistence — alerts survive restarts
- Input validation & friendly error messages (clients care about this)
- Config via `.env` (`python-dotenv`), no secrets in code

## Bot commands
```
/help                        — usage
/watch <coin> above <price>  — alert me when price goes above
/watch <coin> below <price>  — alert me when price goes below
/list                        — my active alerts
/unwatch <id>                — remove an alert
/price <coin>                — current price
```

## Quick start
```bash
cp .env.example .env      # put your @BotFather token in
pip install -r requirements.txt
python bot.py
```

Run it long-term with systemd / a screen session / a $5 VPS:

```ini
# pricebot.service
[Service]
WorkingDirectory=/opt/pricebot
ExecStart=/usr/bin/python3 bot.py
Restart=always
```

## Adapting it to your business
The same skeleton (commands → storage → background loop → notification)
fits most client orders: price drop alerts for e-commerce, stock/availability
watchers, form-lead notifications, uptime pings with custom thresholds.
The data source is one function — `fetch_prices()` — everything else stays.
