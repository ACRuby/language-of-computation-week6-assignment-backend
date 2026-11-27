"""Read the real books from books.csv (goodbooks-10k): books, authors, and who wrote what.

Pure: no database, no randomness. The same file always gives the same rows,
with book_id = the CSV's own book_id (1 = the most-rated book).

ISBNs are repaired with the week 4 rules (isbn.py); author names are split
into first and last names with the week 2 rules.
"""
import csv
from decimal import Decimal
from pathlib import Path

from app import isbn

SUFFIXES = {'Jr.', 'Jr', 'Sr.', 'Sr', 'II', 'III', 'IV'}
# Lower-case-style name particles that belong with the surname ("Le Guin", "de Balzac").
PARTICLES = {'de', 'De', 'da', 'Da', 'del', 'della', 'di', 'Di', 'du', 'Du', 'la', 'La',
             'le', 'Le', 'van', 'Van', 'von', 'Von', 'der', 'den', 'ten', 'St.'}


def split_name(full_name: str) -> tuple[str | None, str]:
    """'Ursula K. Le Guin' -> ('Ursula K.', 'Le Guin'); 'Homer' -> (None, 'Homer')."""
    parts = full_name.split()
    if len(parts) == 1:
        return None, parts[0]
    last = [parts.pop()]
    if last[0] in SUFFIXES and len(parts) > 1:
        last.insert(0, parts.pop())
    while len(parts) > 1 and parts[-1] in PARTICLES:
        last.insert(0, parts.pop())
    return ' '.join(parts), ' '.join(last)


def clean_year(raw: str) -> int | None:
    """'2008.0' -> 2008. Ancient works have negative years, which the schema refuses; store as unknown."""
    if not raw.strip():
        return None
    year = int(float(raw))
    return year if year > 0 else None


def read_catalog(csv_path: Path) -> dict:
    """Returns {"books": [...], "authors": [...], "book_authors": [...], "author_names": {book_id: [names]}}."""
    with open(csv_path, encoding="utf-8", newline="") as f:
        records = sorted(csv.DictReader(f), key=lambda r: int(r["book_id"]))   # popularity order
    books, authors, book_authors, author_names = [], [], [], {}
    author_ids: dict[tuple, int] = {}
    seen_isbn, seen_isbn13 = set(), set()
    for r in records:
        book_id = int(r["book_id"])
        fixed = isbn.resolve(r["isbn"], r["isbn13"])
        # An ISBN another book already has is dropped rather than refused (none in this file).
        isbn10 = fixed.isbn if fixed.isbn not in seen_isbn else None
        isbn13 = fixed.isbn13 if fixed.isbn13 not in seen_isbn13 else None
        seen_isbn.add(isbn10)
        seen_isbn13.add(isbn13)
        books.append({
            "book_id": book_id, "isbn": isbn10, "isbn13": isbn13, "title": r["title"].strip(),
            "publication_year": clean_year(r["original_publication_year"]),
            "language": r["language_code"].strip() or None,
            "goodreads_book_id": int(r["goodreads_book_id"]),
            "average_rating": Decimal(r["average_rating"]) if r["average_rating"].strip() else None,
            "ratings_count": int(r["ratings_count"]) if r["ratings_count"].strip() else None,
            "image_url": r["image_url"].strip() or None,
            "small_image_url": r["small_image_url"].strip() or None,
        })
        # dict.fromkeys drops a name listed twice on one book, keeping order.
        names = list(dict.fromkeys(n.strip() for n in r["authors"].split(",") if n.strip()))
        author_names[book_id] = names
        linked = []
        for name in names:
            first, last = split_name(name)
            if (first, last) not in author_ids:
                author_ids[(first, last)] = len(authors) + 1
                authors.append({"author_id": len(authors) + 1, "first_name": first, "last_name": last})
            author_id = author_ids[(first, last)]
            if author_id in linked:   # two spellings that resolve to the same author: link once
                continue
            linked.append(author_id)
            book_authors.append({"book_id": book_id, "author_id": author_id, "author_order": len(linked)})
    return {"books": books, "authors": authors, "book_authors": book_authors, "author_names": author_names}
