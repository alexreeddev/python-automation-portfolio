# JavaScript-Site Scraper (Playwright)

Обычный requests+BeautifulSoup не видит контент, если сайт рендерит его
яваскриптом (React/Vue) или прикручен бот-детект. Здесь — рабочий подход
через Playwright + Chromium.

Демо-цель: [quotes.toscrape.com/js](https://quotes.toscrape.com/js/) — данные
появляются только после выполнения JS, чистый HTTP-клиент получает пустую страницу.

```
pip install -r requirements.txt
playwright install chromium

python js_scraper.py --pages 2 --out quotes.csv
python js_scraper.py --headed          # смотреть глазами
python js_scraper.py --proxy proxies.txt
```

Что учтено:
- настоящий Chromium, headless или с окном
- спрятаны типичные признаки автоматизации: флаг
  --disable-blink-features=AutomationControlled, navigator.webdriver,
  живой UA/viewport/locale
- случайные паузы и скролл, ожидание по состоянию страницы (networkidle,
  wait_for_selector) вместо слепых sleep
- пагинация тоже на JS — Next-кнопка рендерится скриптом
- прокси-лист ротируется по страницам
- экспорт CSV/JSON

Примеры вывода: [sample_quotes.json](sample_quotes.json), [sample_quotes.csv](sample_quotes.csv).

Под Cloudflare-класс защиту тот же скелет работает с платными ротационными
прокси и хранением сессий.
