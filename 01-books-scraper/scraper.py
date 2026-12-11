"""
Book Catalog Scraper — production-ready web scraping demo.

Scrapes the demo catalog at books.toscrape.com using polite-crawling best
practices: retries with exponential backoff, User-Agent rotation, request
throttling, and structured CSV/JSON export.

Usage:
    python scraper.py --pages 3 --format csv --out books
    python scraper.py --pages 0 --max-books 50 --format json
    python scraper.py --delay 2.0 --verbose
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import random
import re
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterator

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://books.toscrape.com/catalogue/"

# A small pool of real browser User-Agents, rotated per request.
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/129.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:132.0) Gecko/20100101 Firefox/132.0",
]

RATING_MAP = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}

log = logging.getLogger("scraper")


@dataclass
class Book:
    """One product record, ready for export."""

    title: str
    price: float
    currency: str
    rating: int
    in_stock: int
    category: str
    upc: str
    description: str
    url: str


class Scraper:
    """Stateful HTTP scraper with retry / backoff / throttling."""

    def __init__(self, delay: float = 1.0, retries: int = 3, timeout: int = 15):
        self.delay = delay
        self.retries = retries
        self.timeout = timeout
        self.session = requests.Session()
        self.fetched = 0

    # ------------------------------------------------------------------ HTTP
    def get(self, url: str) -> str | None:
        """GET a page with rotating UA and exponential backoff on failure."""
        for attempt in range(1, self.retries + 1):
            headers = {
                "User-Agent": random.choice(USER_AGENTS),
                "Accept-Language": "en-US,en;q=0.9",
            }
            try:
                resp = self.session.get(url, headers=headers, timeout=self.timeout)
                resp.raise_for_status()
                # Some sites declare a legacy charset (ISO-8859-1) but serve
                # UTF-8 — trust the bytes, not the <meta> tag, or the parsed
                # text fills up with mojibake ("Â£", "â").
                if resp.encoding and resp.encoding.lower() in (
                    "iso-8859-1", "latin-1", "windows-1252",
                ):
                    resp.encoding = resp.apparent_encoding or "utf-8"
                self.fetched += 1
                time.sleep(self.delay + random.uniform(0, 0.5))  # polite throttle
                return resp.text
            except requests.RequestException as exc:
                wait = 2 ** attempt
                log.warning("attempt %s/%s failed (%s) — retrying in %ss",
                            attempt, self.retries, exc, wait)
                time.sleep(wait)
        log.error("giving up on %s after %s attempts", url, self.retries)
        return None

    # -------------------------------------------------------------- parsing
    @staticmethod
    def _listing_links(html: str) -> list[str]:
        soup = BeautifulSoup(html, "html.parser")
        links = [
            BASE_URL + a["href"]
            for a in soup.select("article.product_pod h3 a")
        ]
        return links

    @staticmethod
    def _next_page(html: str) -> str | None:
        soup = BeautifulSoup(html, "html.parser")
        nxt = soup.select_one("li.next a")
        return (BASE_URL + nxt["href"]) if nxt else None

    @staticmethod
    def _book(html: str, url: str) -> Book:
        soup = BeautifulSoup(html, "html.parser")

        # Price like "£51.77" — sites often lie about their encoding, so the
        # currency glyph may arrive mangled ("Â£51.77"). Parse defensively:
        # pull the last non-numeric glyph as currency, the rest as the amount.
        price_text = soup.select_one("p.price_color").get_text(strip=True)
        m = re.search(r"([^\d.,\s]+)\s*([\d.,]+)", price_text)
        currency = m.group(1)[-1] if m else ""
        price = float(m.group(2).replace(",", "")) if m else 0.0

        stock_text = soup.select_one("p.instock.availability").get_text(strip=True)
        in_stock = int("".join(ch for ch in stock_text if ch.isdigit()) or 0)

        rating_word = soup.select_one("p.star-rating")["class"][1]

        return Book(
            title=soup.select_one("h1").get_text(strip=True),
            price=price,
            currency=currency,
            rating=RATING_MAP.get(rating_word, 0),
            in_stock=in_stock,
            category=soup.select_one("ul.breadcrumb li:nth-of-type(3) a").get_text(strip=True),
            upc=soup.select_one("table tr:first-child td").get_text(strip=True),
            description=(
                soup.select_one("#product_description ~ p").get_text(strip=True)
                if soup.select_one("#product_description")
                else ""
            ),
            url=url,
        )

    # ------------------------------------------------------------------ run
    def run(self, pages: int, max_books: int) -> list[Book]:
        """Crawl up to `pages` listing pages (0 = all), collecting book details."""
        books: list[Book] = []
        seen: set[str] = set()
        url: str | None = BASE_URL + "page-1.html"

        page_no = 0
        while url and (pages == 0 or page_no < pages):
            log.info("fetching listing %s", url)
            html = self.get(url)
            if html is None:
                break

            for link in self._listing_links(html):
                if link in seen or (max_books and len(books) >= max_books):
                    continue
                seen.add(link)
                detail_html = self.get(link)
                if detail_html:
                    books.append(self._book(detail_html, link))
                    log.info("[%s] %s", len(books), books[-1].title)

            if max_books and len(books) >= max_books:
                break
            url = self._next_page(html)
            page_no += 1

        return books


# ------------------------------------------------------------------- export
def export(books: list[Book], out: str, fmt: str) -> Path:
    """Write results to CSV or JSON and return the file path."""
    path = Path(f"{out}.{fmt}")
    rows = [asdict(b) for b in books]

    if fmt == "csv":
        with path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)
    else:
        path.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")

    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scrape books.toscrape.com demo catalog")
    parser.add_argument("--pages", type=int, default=2,
                        help="listing pages to visit, 0 = all (default: 2)")
    parser.add_argument("--max-books", type=int, default=20,
                        help="stop after N books (default: 20)")
    parser.add_argument("--delay", type=float, default=1.0,
                        help="polite delay between requests, seconds")
    parser.add_argument("--format", choices=["csv", "json"], default="csv")
    parser.add_argument("--out", default="books", help="output file name without extension")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
    )

    started = time.time()
    books = Scraper(delay=args.delay).run(args.pages, args.max_books)
    if not books:
        log.error("no books collected")
        return 1

    path = export(books, args.out, args.format)
    log.info("done: %s books in %.1fs -> %s", len(books), time.time() - started, path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
