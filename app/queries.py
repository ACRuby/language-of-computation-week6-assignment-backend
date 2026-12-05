"""SQL that several endpoints share, plus the paging helper.

Each SELECT here returns rows already shaped like the models in models.py,
so an endpoint can hand them straight back as JSON.
"""
import math

from fastapi import Query
from psycopg import Connection

from app import clock


class Paging:
    """?page=1&page_size=20 on every list endpoint (page_size at most 100)."""

    def __init__(self, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
        self.page = page
        self.page_size = page_size

    @property
    def limit(self) -> int:
        return self.page_size

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    def result(self, items: list, total: int) -> dict:
        return {
            "items": items,
            "total": total,
            "page": self.page,
            "page_size": self.page_size,
            "pages": math.ceil(total / self.page_size) if total else 0,
        }


def where(conditions: list[str]) -> str:
    return ("WHERE " + " AND ".join(conditions)) if conditions else ""


def paged(conn: Connection, select: str, from_where: str, order_by: str, params: dict, paging: Paging) -> dict:
    """Run a list query twice: once to count every match, once for this page."""
    total = conn.execute(f"SELECT count(*) AS n {from_where}", params).fetchone()["n"]
    rows = conn.execute(
        f"{select} {from_where} ORDER BY {order_by} LIMIT %(_limit)s OFFSET %(_offset)s",
        {**params, "_limit": paging.limit, "_offset": paging.offset},
    ).fetchall()
    return paging.result(rows, total)


# --- Books -------------------------------------------------------------------

BOOK_SELECT = """
SELECT b.book_id, b.title, b.isbn, b.isbn13, b.publication_year, b.language,
       b.average_rating::float AS average_rating, b.ratings_count, b.image_url, b.small_image_url,
       b.edition, b.page_count, b.date_added, b.goodreads_book_id,
       COALESCE(au.authors, '[]'::json) AS authors,
       CASE WHEN c.category_id IS NULL THEN NULL
            ELSE json_build_object('category_id', c.category_id, 'category_name', c.category_name) END AS category,
       CASE WHEN p.publisher_id IS NULL THEN NULL
            ELSE json_build_object('publisher_id', p.publisher_id, 'publisher_name', p.publisher_name) END AS publisher,
       cc.copies_total, cc.copies_available
"""

# The joins that add authors, category, publisher and copy counts to each book.
# BOOK_FROM uses the whole books table; the book list puts a single page of
# books in its place first (see routers/books.py), which is much faster.
BOOK_JOINS = """
LEFT JOIN categories c ON c.category_id = b.category_id
LEFT JOIN publishers p ON p.publisher_id = b.publisher_id
LEFT JOIN LATERAL (
    SELECT json_agg(json_build_object('author_id', a.author_id,
                                      'name', concat_ws(' ', a.first_name, a.last_name))
                    ORDER BY ba.author_order) AS authors
    FROM book_authors ba JOIN authors a ON a.author_id = ba.author_id
    WHERE ba.book_id = b.book_id) au ON true
LEFT JOIN LATERAL (
    SELECT count(*)::int AS copies_total,
           (count(*) FILTER (WHERE copy_status = 'Available'))::int AS copies_available
    FROM book_copies WHERE book_id = b.book_id) cc ON true
"""

BOOK_FROM = "FROM books b " + BOOK_JOINS

COPY_COLUMNS = """copy_id, book_id, barcode, acquisition_date, condition, shelf_location,
                  replacement_cost::float AS replacement_cost, copy_status"""


def get_book(conn: Connection, book_id: int) -> dict | None:
    book = conn.execute(f"{BOOK_SELECT} {BOOK_FROM} WHERE b.book_id = %s", (book_id,)).fetchone()
    if book is None:
        return None
    book["copies"] = conn.execute(
        f"SELECT {COPY_COLUMNS} FROM book_copies WHERE book_id = %s ORDER BY copy_id", (book_id,)
    ).fetchall()
    book["waiting_reservations"] = conn.execute(
        "SELECT count(*) AS n FROM reservations WHERE book_id = %s AND reservation_status = 'Waiting'",
        (book_id,),
    ).fetchone()["n"]
    return book


def get_copy(conn: Connection, copy_id: int) -> dict | None:
    return conn.execute(
        f"""SELECT {', '.join('c.' + c.strip() for c in COPY_COLUMNS.split(','))}, b.title,
               (SELECT loan_id FROM loans l WHERE l.copy_id = c.copy_id
                  AND l.return_date IS NULL AND l.loan_status NOT IN ('Lost', 'Purchased')) AS current_loan_id,
               (SELECT reservation_id FROM reservations r WHERE r.held_copy_id = c.copy_id
                  AND r.reservation_status = 'Ready for Pickup') AS held_for_reservation_id
            FROM book_copies c JOIN books b ON b.book_id = c.book_id
            WHERE c.copy_id = %s""",
        (copy_id,),
    ).fetchone()


# --- Loans -------------------------------------------------------------------
# A loan is "open" while it has no return date and isn't marked Lost or Purchased.
# 'Overdue' is never stored: it is worked out from today's date every time.

OPEN_LOAN = "(l.return_date IS NULL AND l.loan_status NOT IN ('Lost', 'Purchased'))"

LOAN_SELECT = f"""
SELECT l.loan_id, l.copy_id, c.barcode, c.book_id, b.title, b.small_image_url,
       l.member_id, concat_ws(' ', m.first_name, m.last_name) AS member_name,
       l.checkout_date, l.due_date, l.return_date, l.renewal_count,
       CASE WHEN {OPEN_LOAN} AND l.due_date < %(today)s THEN 'Overdue'
            WHEN {OPEN_LOAN} THEN 'Checked Out'
            ELSE l.loan_status END AS loan_status,
       CASE WHEN {OPEN_LOAN} AND l.due_date < %(today)s THEN (%(today)s - l.due_date) ELSE 0 END AS days_overdue,
       l.checked_out_by, l.returned_to
"""

LOAN_FROM = """
FROM loans l
JOIN book_copies c ON c.copy_id = l.copy_id
JOIN books b       ON b.book_id = c.book_id
JOIN members m     ON m.member_id = l.member_id
"""


def get_loan(conn: Connection, loan_id: int) -> dict | None:
    return conn.execute(
        f"{LOAN_SELECT} {LOAN_FROM} WHERE l.loan_id = %(id)s", {"id": loan_id, "today": clock.today()}
    ).fetchone()


# --- Fines -------------------------------------------------------------------

FINE_SELECT = """
SELECT f.fine_id, f.loan_id, l.member_id, concat_ws(' ', m.first_name, m.last_name) AS member_name,
       c.book_id, b.title, f.fine_type, f.fine_date,
       f.amount_assessed::float AS amount_assessed, f.amount_paid::float AS amount_paid,
       CASE WHEN f.payment_status = 'Waived' THEN 0
            ELSE (f.amount_assessed - f.amount_paid)::float END AS outstanding,
       f.payment_status, f.payment_date,
       EXISTS (SELECT 1 FROM fee_overrides o WHERE o.fine_id = f.fine_id) AS overridden
"""

FINE_FROM = """
FROM fines f
JOIN loans l       ON l.loan_id = f.loan_id
JOIN members m     ON m.member_id = l.member_id
JOIN book_copies c ON c.copy_id = l.copy_id
JOIN books b       ON b.book_id = c.book_id
"""


def get_fine(conn: Connection, fine_id: int) -> dict | None:
    return conn.execute(f"{FINE_SELECT} {FINE_FROM} WHERE f.fine_id = %s", (fine_id,)).fetchone()


# --- Reservations ------------------------------------------------------------

RESERVATION_SELECT = """
SELECT r.reservation_id, r.member_id, concat_ws(' ', m.first_name, m.last_name) AS member_name,
       r.book_id, b.title, b.small_image_url, r.reservation_date, r.expiration_date,
       r.reservation_status, r.notification_date, r.held_copy_id, hc.barcode AS held_copy_barcode,
       CASE WHEN r.reservation_status = 'Waiting' THEN (
           SELECT count(*)::int FROM reservations q
           WHERE q.book_id = r.book_id AND q.reservation_status = 'Waiting'
             AND (q.reservation_date, q.reservation_id) <= (r.reservation_date, r.reservation_id))
       END AS queue_position
"""

RESERVATION_FROM = """
FROM reservations r
JOIN members m ON m.member_id = r.member_id
JOIN books b   ON b.book_id = r.book_id
LEFT JOIN book_copies hc ON hc.copy_id = r.held_copy_id
"""


def get_reservation(conn: Connection, reservation_id: int) -> dict | None:
    return conn.execute(
        f"{RESERVATION_SELECT} {RESERVATION_FROM} WHERE r.reservation_id = %s", (reservation_id,)
    ).fetchone()


# --- Purchases ---------------------------------------------------------------

PURCHASE_SELECT = """
SELECT p.purchase_id, p.loan_id, p.member_id, concat_ws(' ', m.first_name, m.last_name) AS member_name,
       p.copy_id, c.barcode, c.book_id, b.title, p.purchase_date,
       p.price::float AS price, p.amount_paid::float AS amount_paid,
       (p.price - p.amount_paid)::float AS outstanding,
       p.payment_status, p.payment_date, p.sold_by,
       EXISTS (SELECT 1 FROM fee_overrides o WHERE o.purchase_id = p.purchase_id) AS overridden
"""

PURCHASE_FROM = """
FROM purchases p
JOIN members m     ON m.member_id = p.member_id
JOIN book_copies c ON c.copy_id = p.copy_id
JOIN books b       ON b.book_id = c.book_id
"""


def get_purchase(conn: Connection, purchase_id: int) -> dict | None:
    return conn.execute(f"{PURCHASE_SELECT} {PURCHASE_FROM} WHERE p.purchase_id = %s", (purchase_id,)).fetchone()


# --- Fee overrides (the audit trail) -------------------------------------------

OVERRIDE_SELECT = """
SELECT o.override_id, o.fine_id, o.purchase_id, o.staff_id,
       CASE WHEN s.staff_id IS NULL THEN NULL ELSE concat_ws(' ', s.first_name, s.last_name) END AS staff_name,
       o.override_date, o.action, o.old_amount::float AS old_amount, o.new_amount::float AS new_amount, o.reason,
       COALESCE(fl.member_id, p.member_id) AS member_id
"""

OVERRIDE_FROM = """
FROM fee_overrides o
LEFT JOIN staff s     ON s.staff_id = o.staff_id
LEFT JOIN fines f     ON f.fine_id = o.fine_id
LEFT JOIN loans fl    ON fl.loan_id = f.loan_id
LEFT JOIN purchases p ON p.purchase_id = o.purchase_id
"""


# --- Members -----------------------------------------------------------------

def fee_balance(conn: Connection, member_id: int):
    """What the member owes: unpaid fines (waived ones don't count) plus unpaid book purchases. A Decimal."""
    return conn.execute(
        """SELECT
             (SELECT COALESCE(sum(f.amount_assessed - f.amount_paid), 0)
                FROM fines f JOIN loans l ON l.loan_id = f.loan_id
                WHERE l.member_id = %(m)s AND f.payment_status IN ('Unpaid', 'Partially Paid'))
           + (SELECT COALESCE(sum(p.price - p.amount_paid), 0)
                FROM purchases p WHERE p.member_id = %(m)s AND p.payment_status <> 'Paid') AS owed""",
        {"m": member_id},
    ).fetchone()["owed"]

MEMBERSHIP_COLUMNS = """membership_id, member_id, membership_type, start_date, expiration_date,
                        membership_status"""


def current_membership(conn: Connection, member_id: int) -> dict | None:
    """The membership covering today (latest start first), whatever its status."""
    return conn.execute(
        f"""SELECT {MEMBERSHIP_COLUMNS} FROM memberships
            WHERE member_id = %(m)s AND start_date <= %(today)s
              AND (expiration_date IS NULL OR expiration_date >= %(today)s)
            ORDER BY start_date DESC, membership_id DESC LIMIT 1""",
        {"m": member_id, "today": clock.today()},
    ).fetchone()
