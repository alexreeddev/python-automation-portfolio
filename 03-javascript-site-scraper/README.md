# 🕸️ JavaScript-Site Scraper (Playwright)

Plain `requests` + BeautifulSoup fails on two very common site types:
content rendered by JavaScript (React/Vue SPAs) and sites protected by bot
detection. This project shows how I handle that class of targets with
**Playwright + Chromium** and clean anti-bot hygiene.

Demo target: [quotes.toscrape.com/js](https://quotes.toscrape.com/js/) —
its data only exists after JavaScript executes, so a raw HTTP client sees
an empty page.

## What it shows
- Real Chromium rendering, headless or `--headed`
- Automation tells hidden: `--disable-blink-features=AutomationControlled`,
  `navigator.webdriver` patched via init script, realistic UA / viewport / locale
- Human-like randomised pauses + scroll behaviour
- Waits tied to real page state (`networkidle`, `wait_for_selector`) instead of
  blind sleeps
- JS-driven pagination (the Next button itself is rendered by JS)
- Optional proxy list (`--proxy proxies.txt`) rotated per page
- CSV / JSON export

## Quick start
```bash
pip install -r requirements.txt
playwright install chromium

python js_scraper.py --pages 2 --out quotes.csv
python js_scraper.py --headed        # watch the browser do the work
```

## Real sample output
Generated with the commands above — see [`sample_quotes.json`](sample_quotes.json)
(30 quotes, 3 pages) and [`sample_quotes.csv`](sample_quotes.csv) (20 quotes).

## Typical client use cases this pattern covers
- React/Vue SPAs where data isn't in the initial HTML
- Sites behind light bot checks (403s / empty bodies for plain HTTP clients)
- Anything needing screenshots or in-page interactions before extraction

For hard anti-bot layers (Cloudflare/PerimeterX class) the same skeleton is
used with commercial rotating-proxy pools and session management.
