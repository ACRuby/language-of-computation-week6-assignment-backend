"""Fill an empty database from the data files.

The API runs this by itself the first time it starts. To wipe everything and
load the files again (inside Docker):

    docker compose exec api python -m app.seed --reset

It loads:
  * data/books.csv: the 10,000 real books and their authors (catalog.py).
  * data/sample/*.csv: the fake library data (categories, publishers, each
    book's made-up category and publisher, staff, members, memberships,
    copies, loans, fines, reservations), made by sample_data.py.

Dates are moved forward: the fake data was made "as of" the date in
data/sample/generated.json, and every date in it is shifted by the days since
then, so loans due "3 days ago" in the files are due 3 days before the day
you load them. The data never goes stale.
"""
import argparse
import csv
import json
from datetime import date, timedelta
from pathlib import Path

from psycopg import Connection

from app import clock, config, db
from app.catalog import read_catalog
from app.sample_data import ABOUT_FILE, COLUMNS, DATE_COLUMNS, SAMPLE_DIR

TABLES = ["fee_overrides", "purchases", "fines", "reservations", "loans", "memberships", "book_copies",
          "book_authors", "books", "authors", "members", "staff", "publishers", "categories"]


def is_empty(conn: Connection) -> bool:
    return conn.execute("SELECT NOT EXISTS (SELECT 1 FROM books) AS empty").fetchone()["empty"]


def reset(conn: Connection) -> None:
    """Delete every row in every table and restart the id counters at 1."""
    conn.execute(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE")


def insert_many(conn: Connection, table: str, rows: list[dict]) -> None:
    """Insert rows that already carry their own ids.

    OVERRIDING SYSTEM VALUE lets us use the ids in the files (normally
    PostgreSQL picks them), so loans keep pointing at the right copies and members.
    """
    if not rows:
        return
    cols = list(rows[0])
    sql = (f"INSERT INTO {table} ({', '.join(cols)}) OVERRIDING SYSTEM VALUE "
           f"VALUES ({', '.join(f'%({c})s' for c in cols)})")
    with conn.cursor() as cur:
        cur.executemany(sql, rows)


def fix_id_counters(conn: Connection) -> None:
    """After using the files' ids, move each id counter past the highest one, so new records don't collide."""
    for table, col in [("categories", "category_id"), ("publishers", "publisher_id"), ("authors", "author_id"),
                       ("staff", "staff_id"), ("members", "member_id"), ("books", "book_id"),
                       ("book_copies", "copy_id"), ("memberships", "membership_id"), ("loans", "loan_id"),
                       ("fines", "fine_id"), ("reservations", "reservation_id"), ("purchases", "purchase_id"),
                       ("fee_overrides", "override_id")]:
        conn.execute(f"SELECT setval(pg_get_serial_sequence('{table}', '{col}'), "
                     f"COALESCE((SELECT max({col}) FROM {table}), 0) + 1, false)")


def read_sample(sample_dir: Path, shift: timedelta) -> dict[str, list[dict]]:
    """Read every sample CSV: keep the database columns, turn blanks into NULL, move the dates."""
    tables = {}
    for table, cols in COLUMNS.items():
        with open(sample_dir / f"{table}.csv", encoding="utf-8-sig", newline="") as f:
            rows = []
            for raw in csv.DictReader(f):
                row = {}
                for c in cols:
                    value = (raw.get(c) or "").strip()
                    if value == "":
                        row[c] = None
                    elif c in DATE_COLUMNS:
                        row[c] = date.fromisoformat(value) + shift
                    else:
                        row[c] = value   # PostgreSQL turns "25.00" or "3" into the column's type
                rows.append(row)
        tables[table] = rows
    return tables


def seed(conn: Connection, books_csv: Path | None = None, sample_dir: Path | None = None,
         today: date | None = None) -> dict[str, int]:
    """Load everything into an empty database. Returns how many rows went into each table."""
    if not is_empty(conn):
        raise RuntimeError("The database already has books; use --reset to start over.")
    sample_dir = sample_dir or SAMPLE_DIR
    about = json.loads((sample_dir / ABOUT_FILE).read_text(encoding="utf-8"))
    shift = (today or clock.today()) - date.fromisoformat(about["as_of"])
    catalog = read_catalog(books_csv or config.BOOKS_CSV)
    sample = read_sample(sample_dir, shift)

    # The real books, with each one's made-up category, publisher and date added.
    details = {int(d["book_id"]): d for d in sample["book_details"]}
    books = [{**b, "category_id": details[b["book_id"]]["category_id"],
              "publisher_id": details[b["book_id"]]["publisher_id"],
              "date_added": details[b["book_id"]]["date_added"]} for b in catalog["books"]]

    for table in ["categories", "publishers"]:
        insert_many(conn, table, sample[table])
    insert_many(conn, "authors", catalog["authors"])
    insert_many(conn, "books", books)
    insert_many(conn, "book_authors", catalog["book_authors"])
    for table in ["staff", "members", "memberships"]:
        insert_many(conn, table, sample[table])

    # Copies go in as Available first, so the loans triggers in schema.sql
    # accept the loans and mark the open ones On Loan, exactly as a real
    # checkout would. Then each copy gets its status from the file (Lost,
    # Damaged, Reserved...). All database rules stay switched on the whole time.
    insert_many(conn, "book_copies", [{**c, "copy_status": "Available"} for c in sample["book_copies"]])
    insert_many(conn, "loans", sample["loans"])
    with conn.cursor() as cur:
        cur.executemany("UPDATE book_copies SET copy_status = %s WHERE copy_id = %s AND copy_status <> %s",
                        [(c["copy_status"], c["copy_id"], c["copy_status"]) for c in sample["book_copies"]
                         if c["copy_status"] != "Available"])
    insert_many(conn, "purchases", sample["purchases"])
    insert_many(conn, "fines", sample["fines"])
    insert_many(conn, "reservations", sample["reservations"])
    insert_many(conn, "fee_overrides", sample["fee_overrides"])
    fix_id_counters(conn)
    # Overdue books still out get their (daily-growing) fines as of today.
    from app.circulation import refresh_overdue_fines
    refresh_overdue_fines(conn)
    counts = {"books": len(books), "authors": len(catalog["authors"])}
    counts.update({t: len(sample[t]) for t in ["book_copies", "members", "staff", "memberships", "loans", "fines",
                                               "reservations", "purchases"]})
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reset", action="store_true", help="delete ALL data first, then load the files again")
    args = parser.parse_args()
    db.open_pool()
    try:
        with db.connection() as conn:
            db.apply_schema(conn)
            if args.reset:
                reset(conn)
            if not is_empty(conn):
                print("The database already has data; nothing changed. Add --reset to start over.")
                return
            counts = seed(conn)
        print("Loaded " + ", ".join(f"{n} {t}" for t, n in counts.items()))
    finally:
        db.close_pool()


if __name__ == "__main__":
    main()
