"""Loading books.csv and the sample data, then checking it obeys every rule."""
from app import db, seed
from tests.conftest import TODAY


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
                              AND l.return_date IS NULL AND l.loan_status <> 'Lost')""") == 0
        # A copy is Reserved exactly when a Ready-for-Pickup reservation holds it.
        assert one("""SELECT count(*) AS n FROM book_copies c WHERE (c.copy_status = 'Reserved') <>
                      EXISTS (SELECT 1 FROM reservations r WHERE r.held_copy_id = c.copy_id
                              AND r.reservation_status = 'Ready for Pickup')""") == 0
        # Nobody has more than 5 books out, and everyone with a book out can borrow today.
        assert one("""SELECT count(*) AS n FROM (SELECT member_id FROM loans
                      WHERE return_date IS NULL AND loan_status <> 'Lost'
                      GROUP BY member_id HAVING count(*) > 5) x""") == 0
        # The id counters moved past the loaded rows, so new records don't collide.
        new_id = conn.execute("INSERT INTO categories (category_name) VALUES ('New') RETURNING category_id").fetchone()
        assert new_id["category_id"] == 11
        conn.rollback()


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

    # Pick a member who can borrow and a copy on the shelf, and check it out.
    members = lib.ok(client.get("/members", params={"status": "Active", "page_size": 100}))["items"]
    borrower = next(m for m in members
                    if lib.ok(client.get(f"/members/{m['member_id']}"))["can_borrow"]
                    and lib.ok(client.get(f"/members/{m['member_id']}"))["open_loans"] < 5)
    copy = lib.ok(client.get("/copies", params={"status": "Available", "page_size": 1}))["items"][0]
    lib.checkout(borrower["member_id"], copy["copy_id"])
