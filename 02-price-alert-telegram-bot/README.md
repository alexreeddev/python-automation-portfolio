# Crypto Price Alert Telegram Bot

Телеграм-бот, который следит за ценой монеты через бесплатный CoinGecko API
и присылает уведомление, когда цена пересекает порог. Хранение алертов в SQLite,
бот асинхронный, весь код в одном файле.

Команды:
```
/watch bitcoin above 100000
/list
/unwatch 1
/price ethereum
```

Запуск:
```
cp .env.example .env    # токен от @BotFather
pip install -r requirements.txt
python bot.py
```

Для постоянной работы хватит любого VPS и systemd:
```ini
[Service]
WorkingDirectory=/opt/pricebot
ExecStart=/usr/bin/python3 bot.py
Restart=always
```

Источник данных — одна функция `fetch_prices()`, остальное не трогается.
На том же скелете (команды → база → фоновая проверка → уведомление) делались
боты для мониторинга цен магазинов, наличия товара и uptime-оповещений.

Смоук-тест без токена: `python test_smoke.py`
