# Book Catalog Scraper

Скрапер каталога на [books.toscrape.com](https://books.toscrape.com) (песочница для парсинга).
Написан так же, как пишу под клиентов: ретраи с бэкоффом, ротация User-Agent,
пауза между запросами, обход страниц каталога, чистовый экспорт в CSV/JSON.

```
pip install -r requirements.txt
python scraper.py --pages 3 --max-books 40 --out books     # csv
python scraper.py --pages 0 --max-books 0 --format json --out catalog
```

Что внутри:
- requests + BeautifulSoup, обход пагинации через next-ссылку
- ретраи/бэкофф/ротация UA — переживает падения сети и мягкие блоки
- защита от кривой кодировки: сайт декларирует ISO-8859-1, а отдаёт UTF-8,
  поэтому настоящая кодировка сниффится по байтам, а не по meta-тегу
- данные складываются в dataclass и выгружаются в CSV/JSON с стабильным порядком колонок

Примеры вывода: [sample_books.csv](sample_books.csv), [sample_books.json](sample_books.json).

Под другой сайт обычно меняются только три метода парсинга
(`_listing_links`, `_next_page`, `_book`) — транспорт (ретраи, паузы, экспорт) остаётся как есть.
