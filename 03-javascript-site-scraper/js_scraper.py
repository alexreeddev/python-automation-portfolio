"""
JavaScript-Site Scraper — Playwright demo with anti-bot hygiene.

Many modern sites render content in the browser (React/Vue) and/or sit behind
bot detection. A plain `requests` call gets an empty shell or a 403. This
project shows how I handle that class of sites:

  * real Chromium via Playwright (headless or headed)
  * automation flags hidden (`--disable-blink-features=AutomationControlled`,
    `navigator.webdriver` patched)
  * realistic UA + viewport + locale
  * human-like delays and randomised scrolling
  * waits tied to real page state (`networkidle`, `wait_for_selector`),
    never blind sleeps
  * optional proxy support (list in proxies.txt, rotated per page)

Demo target: https://quotes.toscrape.com/js/ — a sandbox whose content only
exists after JavaScript executes.

Usage:
    python js_scraper.py --pages 2 --out quotes.csv
    python js_scraper.py --headed            # watch it work
    python js_scraper.py --proxy proxies.txt # rotate proxies
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import random
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urljoin

from playwright.sync_api import sync_playwright

BASE_URL = "https://quotes.toscrape.com/js/"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# Strips the most common headless tells before any site JS runs.
STEALTH_INIT_SCRIPT = """
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
window.chrome = {runtime: {}};
"""

log = logging.getLogger("js-scraper")


@dataclass
class Quote:
    text: str
    author: str
    tags: list[str]


def load_proxies(path: str | None) -> list[dict]:
    """proxies.txt: one line per proxy like http://user:pass@host:port."""
    if not path:
        return []
    lines = Path(path).read_text().split()
    return [{"server": line} for line in lines if line.strip()]


def human_pause(lo: float = 0.6, hi: float = 1.8) -> None:
    """Small random pause — behaves like a person reading the page."""
    time.sleep(random.uniform(lo, hi))


def scrape(pages: int, headed: bool, proxies: list[dict], out: str) -> list[Quote]:
    quotes: list[Quote] = []

    with sync_playwright() as pw:
        launch_args = [
            "--disable-blink-features=AutomationControlled",
            "--no-sandbox",
        ]
        browser = pw.chromium.launch(
            headless=not headed,
            args=launch_args,
            proxy=(proxies[0] if proxies else None),
        )
        context = browser.new_context(
            user_agent=UA,
            viewport={"width": 1366, "height": 820},
            locale="en-US",
            timezone_id="Europe/Berlin",
        )
        context.add_init_script(STEALTH_INIT_SCRIPT)
        page = context.new_page()

        url: str | None = BASE_URL
        visited = 0
        while url and visited < pages:
            log.info("visiting %s", url)
            page.goto(url, wait_until="networkidle")
            page.wait_for_selector(".quote", state="visible")

            # Randomised scroll so the session doesn't look robotic.
            page.mouse.wheel(0, random.randint(250, 600))
            human_pause()

            for node in page.locator(".quote").all():
                quotes.append(Quote(
                    text=node.locator(".text").inner_text(),
                    author=node.locator(".author").inner_text(),
                    tags=node.locator(".tag").all_inner_texts(),
                ))
            log.info("collected %s quotes so far", len(quotes))

            # The Next button is JS-rendered too — follow it if present.
            # Its href is site-root-relative, so resolve it against the
            # current URL instead of naive string concatenation.
            next_btn = page.locator("nav .next a")
            url = (
                urljoin(url, next_btn.get_attribute("href"))
                if next_btn.count() else None
            )
            visited += 1

            # Rotate proxy per page when a list is provided.
            if proxies and visited < pages:
                browser.close()
                browser = pw.chromium.launch(
                    headless=not headed,
                    args=launch_args,
                    proxy=proxies[visited % len(proxies)],
                )
                context = browser.new_context(
                    user_agent=UA,
                    viewport={"width": 1366, "height": 820},
                    locale="en-US",
                )
                context.add_init_script(STEALTH_INIT_SCRIPT)
                page = context.new_page()

        browser.close()

    return quotes


def export(quotes: list[Quote], out: str) -> Path:
    path = Path(out)
    rows = [asdict(q) for q in quotes]
    if path.suffix == ".json":
        path.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        with path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=["text", "author", "tags"])
            writer.writeheader()
            for row in rows:
                writer.writerow({**row, "tags": "; ".join(row["tags"])})
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scrape a JS-rendered site")
    parser.add_argument("--pages", type=int, default=2)
    parser.add_argument("--headed", action="store_true", help="watch the browser")
    parser.add_argument("--proxy", help="proxy list file")
    parser.add_argument("--out", default="quotes.csv")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )

    proxies = load_proxies(args.proxy)
    quotes = scrape(args.pages, args.headed, proxies, args.out)
    if not quotes:
        log.error("nothing collected")
        return 1
    path = export(quotes, args.out)
    log.info("done: %s quotes -> %s", len(quotes), path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
