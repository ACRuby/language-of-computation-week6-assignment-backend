"""The library's rules for lending: checkout, return, renew, lost, holds.

These live in one file, apart from the endpoints, because several endpoints
share them (a return can set a copy aside for the next reservation; so can
cancelling a hold) and because this is where the rules are easiest to read.

The numbers (21 days, 5 books, $0.25 a day...) are in config.py.

Every function takes an open connection and runs inside the caller's
transaction, so a checkout that fails halfway leaves nothing behind.
"""
from datetime import date, timedelta
from decimal import Decimal

from psycopg import Connection

from app import clock, config, queries
from app.errors import Conflict, Invalid, NotFound


# --- Who may borrow ----------------------------------------------------------

def borrow_blockers(conn: Connection, member_id: int) -> list[str]:
    """Reasons a member can't borrow or reserve right now (empty list = they can)."""
    member = conn.execute("SELECT member_status FROM members WHERE member_id = %s", (member_id,)).fetchone()
    if member is None:
        raise NotFound("Member", member_id)
    reasons = []
    if member["member_status"] != "Active":
        reasons.append(f"Member status is {member['member_status']}.")
    current = queries.current_membership(conn, member_id)
    if current is None:
        reasons.append("Member has no membership covering today.")
    elif current["membership_status"] != "Active":
        reasons.append(f"Current membership is {current['membership_status']}.")
    return reasons


def open_loan_count(conn: Connection, member_id: int) -> int:
    return conn.execute(
        f"SELECT count(*) AS n FROM loans l WHERE l.member_id = %s AND {queries.OPEN_LOAN}", (member_id,)
    ).fetchone()["n"]


def _check_staff(conn: Connection, staff_id: int | None) -> None:
    if staff_id is None:
        return
    row = conn.execute("SELECT staff_status FROM staff WHERE staff_id = %s", (staff_id,)).fetchone()
    if row is None:
        raise NotFound("Staff member", staff_id)
    if row["staff_status"] != "Active":
        raise Conflict(f"Staff member {staff_id} is Inactive.")


# --- Holds (reservations) ----------------------------------------------------

def hold_copy_for_next_reservation(conn: Connection, copy_id: int) -> dict | None:
    """If someone is waiting for this copy's title, set the copy aside for them.

    Called whenever a copy becomes free (returned, a hold cancelled or expired).
    The first person in the queue gets it: the copy becomes Reserved and their
    reservation becomes Ready for Pickup, with HOLD_PICKUP_DAYS to collect it.
    Returns that reservation, or None if nobody is waiting.
    """
    copy = conn.execute(
        "SELECT book_id, copy_status FROM book_copies WHERE copy_id = %s FOR UPDATE", (copy_id,)
    ).fetchone()
    if copy is None or copy["copy_status"] != "Available":
        return None
    nxt = conn.execute(
        """SELECT reservation_id FROM reservations
           WHERE book_id = %s AND reservation_status = 'Waiting'
           ORDER BY reservation_date, reservation_id LIMIT 1 FOR UPDATE""",
        (copy["book_id"],),
    ).fetchone()
    if nxt is None:
        return None
    today = clock.today()
    conn.execute("UPDATE book_copies SET copy_status = 'Reserved' WHERE copy_id = %s", (copy_id,))
    conn.execute(
        """UPDATE reservations SET reservation_status = 'Ready for Pickup', held_copy_id = %(c)s,
               notification_date = %(today)s, expiration_date = %(exp)s
           WHERE reservation_id = %(r)s""",
        {"c": copy_id, "today": today, "exp": today + timedelta(days=config.HOLD_PICKUP_DAYS),
         "r": nxt["reservation_id"]},
    )
    return queries.get_reservation(conn, nxt["reservation_id"])


def release_held_copy(conn: Connection, copy_id: int) -> dict | None:
    """A held copy wasn't collected: pass it to the next person, or back to the shelf."""
    conn.execute(
        "UPDATE book_copies SET copy_status = 'Available' WHERE copy_id = %s AND copy_status = 'Reserved'",
        (copy_id,),
    )
    return hold_copy_for_next_reservation(conn, copy_id)


def expire_uncollected_holds(conn: Connection) -> list[int]:
    """Ready-for-Pickup holds past their pickup date become Expired; their copies move on."""
    rows = conn.execute(
        """UPDATE reservations SET reservation_status = 'Expired'
           WHERE reservation_status = 'Ready for Pickup' AND expiration_date < %s
           RETURNING reservation_id, held_copy_id""",
        (clock.today(),),
    ).fetchall()
    for row in rows:
        if row["held_copy_id"] is not None:
            release_held_copy(conn, row["held_copy_id"])
    return [r["reservation_id"] for r in rows]


def place_reservation(conn: Connection, member_id: int, book_id: int) -> dict:
    blockers = borrow_blockers(conn, member_id)
    if blockers:
        raise Conflict("Member can't place reservations: " + " ".join(blockers))
    if conn.execute("SELECT 1 FROM books WHERE book_id = %s", (book_id,)).fetchone() is None:
        raise NotFound("Book", book_id)
    has_it = conn.execute(
        f"""SELECT 1 FROM loans l JOIN book_copies c ON c.copy_id = l.copy_id
            WHERE l.member_id = %s AND c.book_id = %s AND {queries.OPEN_LOAN}""",
        (member_id, book_id),
    ).fetchone()
    if has_it:
        raise Conflict("Member already has this book checked out.")
    row = conn.execute(
        """INSERT INTO reservations (member_id, book_id, reservation_date)
           VALUES (%s, %s, %s) RETURNING reservation_id""",
        (member_id, book_id, clock.today()),
    ).fetchone()
    # If a copy is on the shelf right now, set it aside straight away.
    free = conn.execute(
        """SELECT copy_id FROM book_copies WHERE book_id = %s AND copy_status = 'Available'
           ORDER BY copy_id LIMIT 1 FOR UPDATE""",
        (book_id,),
    ).fetchone()
    if free:
        hold_copy_for_next_reservation(conn, free["copy_id"])
    return queries.get_reservation(conn, row["reservation_id"])


def cancel_reservation(conn: Connection, reservation_id: int) -> dict:
    res = conn.execute(
        "SELECT reservation_status, held_copy_id FROM reservations WHERE reservation_id = %s FOR UPDATE",
        (reservation_id,),
    ).fetchone()
    if res is None:
        raise NotFound("Reservation", reservation_id)
    if res["reservation_status"] not in ("Waiting", "Ready for Pickup"):
        raise Conflict(f"Reservation is already {res['reservation_status']}.")
    conn.execute(
        "UPDATE reservations SET reservation_status = 'Cancelled' WHERE reservation_id = %s", (reservation_id,)
    )
    if res["reservation_status"] == "Ready for Pickup" and res["held_copy_id"] is not None:
        release_held_copy(conn, res["held_copy_id"])
    return queries.get_reservation(conn, reservation_id)


# --- Lending -----------------------------------------------------------------

def checkout(conn: Connection, member_id: int, copy_id: int | None, barcode: str | None,
             staff_id: int | None) -> dict:
    if (copy_id is None) == (barcode is None):
        raise Invalid("Send exactly one of copy_id or barcode.")
    blockers = borrow_blockers(conn, member_id)
    if blockers:
        raise Conflict("Member can't borrow: " + " ".join(blockers))
    if open_loan_count(conn, member_id) >= config.MAX_OPEN_LOANS:
        raise Conflict(f"Member already has {config.MAX_OPEN_LOANS} books out, the most allowed.")
    _check_staff(conn, staff_id)

    # FOR UPDATE locks the copy's row until we finish, so two desks can't lend it at once.
    if copy_id is not None:
        copy = conn.execute("SELECT * FROM book_copies WHERE copy_id = %s FOR UPDATE", (copy_id,)).fetchone()
        if copy is None:
            raise NotFound("Copy", copy_id)
    else:
        copy = conn.execute("SELECT * FROM book_copies WHERE barcode = %s FOR UPDATE", (barcode,)).fetchone()
        if copy is None:
            raise NotFound("Copy with barcode", barcode)

    hold = None
    if copy["copy_status"] == "Reserved":
        hold = conn.execute(
            """SELECT reservation_id, member_id FROM reservations
               WHERE held_copy_id = %s AND reservation_status = 'Ready for Pickup'""",
            (copy["copy_id"],),
        ).fetchone()
        if hold is None or hold["member_id"] != member_id:
            raise Conflict("This copy is being held for another member's reservation.")
    elif copy["copy_status"] != "Available":
        raise Conflict(f"This copy is {copy['copy_status']} and can't be checked out.")

    today = clock.today()
    loan = conn.execute(
        """INSERT INTO loans (copy_id, member_id, checkout_date, due_date, checked_out_by)
           VALUES (%s, %s, %s, %s, %s) RETURNING loan_id""",
        (copy["copy_id"], member_id, today, today + timedelta(days=config.LOAN_DAYS), staff_id),
    ).fetchone()

    # The member's reservation for this title (held copy or still waiting) is now fulfilled.
    if hold is not None:
        conn.execute(
            "UPDATE reservations SET reservation_status = 'Fulfilled' WHERE reservation_id = %s",
            (hold["reservation_id"],),
        )
    else:
        conn.execute(
            """UPDATE reservations SET reservation_status = 'Fulfilled'
               WHERE member_id = %s AND book_id = %s AND reservation_status = 'Waiting'""",
            (member_id, copy["book_id"]),
        )
    return queries.get_loan(conn, loan["loan_id"])


def _open_loan_for_update(conn: Connection, loan_id: int) -> dict:
    loan = conn.execute("SELECT * FROM loans WHERE loan_id = %s FOR UPDATE", (loan_id,)).fetchone()
    if loan is None:
        raise NotFound("Loan", loan_id)
    if loan["return_date"] is not None:
        raise Conflict("This loan was already returned.")
    if loan["loan_status"] == "Lost":
        raise Conflict("This loan is marked Lost.")
    return loan


def overdue_fine_amount(due: date, returned: date) -> Decimal:
    days_late = (returned - due).days
    if days_late <= 0:
        return Decimal("0")
    return min(config.FINE_CAP, config.FINE_PER_DAY * days_late)


def return_loan(conn: Connection, loan_id: int, staff_id: int | None, return_date: date | None) -> dict:
    loan = _open_loan_for_update(conn, loan_id)
    _check_staff(conn, staff_id)
    returned = return_date or clock.today()
    if returned < loan["checkout_date"]:
        raise Conflict("The return date can't be before the checkout date.")
    if returned > clock.today():
        raise Conflict("The return date can't be in the future.")

    # The trigger in schema.sql puts the copy back to Available.
    conn.execute(
        """UPDATE loans SET return_date = %s, loan_status = 'Returned', returned_to = %s
           WHERE loan_id = %s""",
        (returned, staff_id, loan_id),
    )
    fine = None
    amount = overdue_fine_amount(loan["due_date"], returned)
    if amount > 0:
        row = conn.execute(
            """INSERT INTO fines (loan_id, fine_type, fine_date, amount_assessed)
               VALUES (%s, 'Overdue', %s, %s) RETURNING fine_id""",
            (loan_id, returned, amount),
        ).fetchone()
        fine = queries.get_fine(conn, row["fine_id"])
    hold = hold_copy_for_next_reservation(conn, loan["copy_id"])
    return {"loan": queries.get_loan(conn, loan_id), "fine": fine, "hold": hold}


def renew_loan(conn: Connection, loan_id: int) -> dict:
    loan = _open_loan_for_update(conn, loan_id)
    if loan["renewal_count"] >= config.MAX_RENEWALS:
        raise Conflict(f"This loan has already been renewed {config.MAX_RENEWALS} times, the most allowed.")
    waiting = conn.execute(
        """SELECT 1 FROM reservations r JOIN book_copies c ON c.book_id = r.book_id
           WHERE c.copy_id = %s AND r.reservation_status = 'Waiting' LIMIT 1""",
        (loan["copy_id"],),
    ).fetchone()
    if waiting:
        raise Conflict("Another member is waiting for this book, so it can't be renewed.")
    blockers = borrow_blockers(conn, loan["member_id"])
    if blockers:
        raise Conflict("Member can't renew: " + " ".join(blockers))
    conn.execute(
        "UPDATE loans SET due_date = due_date + %s, renewal_count = renewal_count + 1 WHERE loan_id = %s",
        (config.LOAN_DAYS, loan_id),
    )
    return queries.get_loan(conn, loan_id)


def mark_lost(conn: Connection, loan_id: int, staff_id: int | None) -> dict:
    """The borrower lost the book: the copy becomes Lost and they are charged its replacement cost."""
    loan = _open_loan_for_update(conn, loan_id)
    _check_staff(conn, staff_id)
    conn.execute("UPDATE loans SET loan_status = 'Lost' WHERE loan_id = %s", (loan_id,))  # trigger: copy Lost
    cost = conn.execute(
        "SELECT replacement_cost FROM book_copies WHERE copy_id = %s", (loan["copy_id"],)
    ).fetchone()["replacement_cost"]
    fine = None
    if cost is not None and cost > 0:
        row = conn.execute(
            """INSERT INTO fines (loan_id, fine_type, fine_date, amount_assessed)
               VALUES (%s, 'Lost Book', %s, %s) RETURNING fine_id""",
            (loan_id, clock.today(), cost),
        ).fetchone()
        fine = queries.get_fine(conn, row["fine_id"])
    return {"loan": queries.get_loan(conn, loan_id), "fine": fine}


# --- Fines -------------------------------------------------------------------

def pay_fine(conn: Connection, fine_id: int, amount: Decimal, payment_date: date | None) -> dict:
    fine = conn.execute("SELECT * FROM fines WHERE fine_id = %s FOR UPDATE", (fine_id,)).fetchone()
    if fine is None:
        raise NotFound("Fine", fine_id)
    if fine["payment_status"] in ("Paid", "Waived"):
        raise Conflict(f"This fine is already {fine['payment_status']}.")
    owed = fine["amount_assessed"] - fine["amount_paid"]
    if amount > owed:
        raise Conflict(f"That is more than the {owed:.2f} still owed.")
    paid_on = payment_date or clock.today()
    if paid_on < fine["fine_date"]:
        raise Conflict("The payment date can't be before the fine date.")
    new_paid = fine["amount_paid"] + amount
    status = "Paid" if new_paid == fine["amount_assessed"] else "Partially Paid"
    conn.execute(
        "UPDATE fines SET amount_paid = %s, payment_status = %s, payment_date = %s WHERE fine_id = %s",
        (new_paid, status, paid_on, fine_id),
    )
    return queries.get_fine(conn, fine_id)


def waive_fine(conn: Connection, fine_id: int) -> dict:
    fine = conn.execute("SELECT payment_status FROM fines WHERE fine_id = %s FOR UPDATE", (fine_id,)).fetchone()
    if fine is None:
        raise NotFound("Fine", fine_id)
    if fine["payment_status"] in ("Paid", "Waived"):
        raise Conflict(f"This fine is already {fine['payment_status']}.")
    conn.execute("UPDATE fines SET payment_status = 'Waived' WHERE fine_id = %s", (fine_id,))
    return queries.get_fine(conn, fine_id)
