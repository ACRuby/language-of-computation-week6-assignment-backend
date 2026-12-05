"""Loading books.csv and the sample data files, then checking the data obeys every rule."""
import csv
import json
from datetime import date, timedelta

from app import db, seed
from app.sample_data import ABOUT_FILE, COLUMNS, SAMPLE_DIR, write_files
from tests.conftest import TODAY


def test_sample_files_are_exactly_what_the_generator_makes(tmp_path):
    """Nobody has hand-edited the files by accident: regenerating them gives the same bytes."""
    about = json.loads((SAMPLE_DIR / ABOUT_FILE).read_text(encoding="utf-8"))
    write_files(tmp_path, about["seed"], date.fromisoformat(about["as_of"]))
    for table in COLUMNS:
        assert (tmp_path / f"{table}.csv").read_bytes() == (SAMPLE_DIR / f"{table}.csv").read_bytes(), table


def test_seed_loads_every_book_and_consistent_sample_data(client):
    with db.connection() as conn:
        counts = seed.seed(conn, today=TODAY)
    assert counts["books"] == 10000
    assert counts["members"] == 300 and counts["staff"] == 6
    assert counts["loans"] > 1000 and counts["fines"] > 0 and counts["reservations"] > 0

    with db.connection() as conn:
        one = lambda q: conn.execute(q).fetchone()["n"]  # noqa: E731
        # Book 1 in books.csv: ISBN-13 rebuilt from the float 9.78043902348e+12 using the valid ISBN-10.
        hg = conn.execute("SELECT * FROM books WHERE goodreads_book_id = 2767052").fetchone()
        assert hg["isbn"] == "0439023483" and hg["isbn13"] == "9780439023481"
        assert hg["publication_year"] == 2008 and hg["average_rating"] is not None
        # Every book has at least one author, a category and a publisher.
        assert one("SELECT count(*) AS n FROM books b WHERE NOT EXISTS "
                   "(SELECT 1 FROM book_authors ba WHERE ba.book_id = b.book_id)") == 0
        assert one("SELECT count(*) AS n FROM books WHERE category_id IS NULL OR publisher_id IS NULL") == 0
        # A copy is On Loan exactly when it has an open loan.
        assert one("""SELECT count(*) AS n FROM book_copies c WHERE (c.copy_status = 'On Loan') <>
                      EXISTS (SELECT 1 FROM loans l WHERE l.copy_id = c.copy_id
                              AND l.return_date IS NULL AND l.loan_status NOT IN ('Lost', 'Purchased'))""") == 0
        # A copy is Sold exactly when it was bought, and every purchase has its wiped fine on record.
        assert one("""SELECT count(*) AS n FROM book_copies c WHERE (c.copy_status = 'Sold') <>
                      EXISTS (SELECT 1 FROM purchases p WHERE p.copy_id = c.copy_id)""") == 0
        assert one("SELECT count(*) AS n FROM purchases") == 12
        assert one("SELECT count(*) AS n FROM fee_overrides WHERE action = 'Wiped: book purchased'") == 12
        # Every copy of a book costs the same, and prices look like real ones ($x.99).
        assert one("SELECT count(*) AS n FROM (SELECT book_id FROM book_copies GROUP BY book_id "
                   "HAVING count(DISTINCT replacement_cost) > 1) x") == 0
        assert one("SELECT count(*) AS n FROM book_copies WHERE replacement_cost % 1 <> 0.99") == 0
        # A copy is Reserved exactly when a Ready-for-Pickup reservation holds it.
        assert one("""SELECT count(*) AS n FROM book_copies c WHERE (c.copy_status = 'Reserved') <>
                      EXISTS (SELECT 1 FROM reservations r WHERE r.held_copy_id = c.copy_id
                              AND r.reservation_status = 'Ready for Pickup')""") == 0
        # Nobody has more than 5 books out.
        assert one("""SELECT count(*) AS n FROM (SELECT member_id FROM loans
                      WHERE return_date IS NULL AND loan_status NOT IN ('Lost', 'Purchased')
                      GROUP BY member_id HAVING count(*) > 5) x""") == 0
        # The id counters moved past the loaded rows, so new records don't collide.
        new_id = conn.execute("INSERT INTO categories (category_name) VALUES ('New') RETURNING category_id").fetchone()
        assert new_id["category_id"] == 11
        conn.rollback()


def test_titles_and_authors_are_all_in_english_letters(client):
    """data/english_names.csv converts every title and author name written in another alphabet."""
    import unicodedata

    def foreign(text):
        return any(ch.isalpha() and not unicodedata.name(ch, "").startswith("LATIN") for ch in text)

    with db.connection() as conn:
        seed.seed(conn, today=TODAY)
        titles = [r["title"] for r in conn.execute("SELECT title FROM books")]
        names = [" ".join(filter(None, (r["first_name"], r["last_name"])))
                 for r in conn.execute("SELECT first_name, last_name FROM authors")]
        assert len(titles) == 10000
        assert [t for t in titles if foreign(t)] == []
        assert [n for n in names if foreign(n)] == []
        # Accented English letters are kept.
        assert "Les Misérables" in titles and "Mary GrandPré" in names

        def book_authors(book_id):
            return [r["name"] for r in conn.execute(
                """SELECT concat_ws(' ', a.first_name, a.last_name) AS name
                   FROM book_authors ba JOIN authors a ON a.author_id = ba.author_id
                   WHERE ba.book_id = %s ORDER BY ba.author_order""", (book_id,))]

        # The same person in English and another alphabet is now one author, not two.
        assert book_authors(6329) == ["Kyung-Sook Shin", "Chi-Young Kim"]     # Please Look After Mom (Korean)
        assert book_authors(2520) == ["Haruki Murakami"]                       # 1Q84 (Japanese)
        # A translator with no English version is converted, not dropped.
        assert book_authors(157) == ["Dr. Seuss", "Leah Naor"]                 # Green Eggs and Ham (Hebrew)
        # A title with no English version is converted.
        blue = conn.execute("SELECT title, language FROM books WHERE book_id = 1372").fetchone()
        assert (blue["title"], blue["language"]) == ("The Blue Elephant", "ara")


def test_dates_move_forward_to_the_day_the_data_is_loaded(client):
    """Loaded 10 days after the files were made, every date is 10 days later, so nothing goes stale."""
    about = json.loads((SAMPLE_DIR / ABOUT_FILE).read_text(encoding="utf-8"))
    as_of = date.fromisoformat(about["as_of"])
    with open(SAMPLE_DIR / "loans.csv", encoding="utf-8-sig", newline="") as f:
        first_loan = next(csv.DictReader(f))
    with db.connection() as conn:
        seed.seed(conn, today=as_of + timedelta(days=10))
        loan = conn.execute("SELECT checkout_date, due_date FROM loans WHERE loan_id = %s",
                            (int(first_loan["loan_id"]),)).fetchone()
    assert loan["checkout_date"] == date.fromisoformat(first_loan["checkout_date"]) + timedelta(days=10)
    assert loan["due_date"] == date.fromisoformat(first_loan["due_date"]) + timedelta(days=10)


def test_seeded_data_works_through_the_api(client, lib):
    with db.connection() as conn:
        seed.seed(conn, today=TODAY)
    top = lib.ok(client.get("/books", params={"page_size": 1}))
    assert top["total"] == 10000
    assert top["items"][0]["title"].startswith("The Hunger Games")
    assert top["items"][0]["authors"][0]["name"] == "Suzanne Collins"
    harry = lib.ok(client.get("/books", params={"q": "sorcerer's stone"}))["items"][0]
    assert [a["name"] for a in harry["authors"]] == ["J.K. Rowling", "Mary GrandPré"]
    stats = lib.ok(client.get("/stats"))
    assert stats["books"] == 10000 and stats["open_loans"] > 0 and stats["overdue_loans"] > 0
    assert stats["members"] == 300 and stats["ready_for_pickup"] > 0

    # Pick a member who can borrow and a copy on the shelf, and check it out.
    members = lib.ok(client.get("/members", params={"status": "Active", "page_size": 100}))["items"]
    borrower = next(d for d in (lib.ok(client.get(f"/members/{m['member_id']}")) for m in members)
                    if d["can_borrow"] and d["open_loans"] < 5)
    copy = lib.ok(client.get("/copies", params={"status": "Available", "page_size": 1}))["items"][0]
    lib.checkout(borrower["member_id"], copy["copy_id"])
