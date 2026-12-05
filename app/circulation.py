"""The library's rules for lending: checkout, return, renew, lost, holds.

These live in one file, apart from the endpoints, because several endpoints
share them (a return can set a copy aside for the next reservation; so can
cancelling a hold) and because this is where the rules are easiest to read.

The numbers (21 days, $20 / $25 fee limits, 90 days, $0.25 a day...) are in config.py.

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


def money(amount) -> str:
    return f"${Decimal(amount):.2f}"


# --- Overdue fines grow every day --------------------------------------------

def refresh_overdue_fines(conn: Connection) -> None:
    """Bring every overdue fine up to date for today.

    Each overdue book that is still out has one Overdue fine, which grows by
    FINE_PER_DAY for every day late, up to FINE_CAP. It is recalculated every
    time fines or balances are looked at, so it is always current; there is
    no separate daily job to forget. A fine a supervisor has overridden or
    waived is left alone. Paying part of a fine while the book is still out
    is fine: as it grows, it goes from Paid back to Partially Paid.
    """
    today = clock.today()
    params = {"today": today, "rate": config.FINE_PER_DAY, "cap": config.FINE_CAP}
    # New overdue books get their fine (dated the first day they were late).
    conn.execute(
        f"""INSERT INTO fines (loan_id, fine_type, fine_date, amount_assessed)
            SELECT l.loan_id, 'Overdue', l.due_date + 1, LEAST(%(cap)s, %(rate)s * (%(today)s - l.due_date))
            FROM loans l
            WHERE {queries.OPEN_LOAN} AND l.due_date < %(today)s
            ON CONFLICT (loan_id) WHERE fine_type = 'Overdue' DO NOTHING""",
        params,
    )
    # Existing ones grow to today's amount.
    conn.execute(
        f"""UPDATE fines f SET
              amount_assessed = new.amount,
              payment_status = CASE WHEN f.amount_paid = 0 THEN 'Unpaid'
                                    WHEN f.amount_paid < new.amount THEN 'Partially Paid'
                                    ELSE 'Paid' END
            FROM (SELECT l.loan_id, LEAST(%(cap)s, %(rate)s * (%(today)s - l.due_date)) AS amount
                  FROM loans l WHERE {queries.OPEN_LOAN} AND l.due_date < %(today)s) AS new
            WHERE f.loan_id = new.loan_id AND f.fine_type = 'Overdue'
              AND f.payment_status <> 'Waived' AND f.amount_assessed < new.amount
              AND NOT EXISTS (SELECT 1 FROM fee_overrides o WHERE o.fine_id = f.fine_id)""",
        params,
    )


def checkout_rule(balance: Decimal) -> str:
    """Which checkout limit a fee balance puts a member under."""
    if balance > config.FEE_BLOCK_OVER:
        return "blocked"
    if balance >= config.FEE_ONE_BOOK_AT:
        return "one book at a time"
    return "no limit"


def checkout_blockers(conn: Connection, member_id: int) -> list[str]:
    """Every reason the member can't check out a book right now (empty list = they can).

    On top of borrow_blockers (member and membership status), these are the
    fee and overdue rules from config.py:
      * a book LONG_OVERDUE_DAYS or more overdue must be returned (and its
        fines paid) or bought;
      * fines on a book that came back that late, and unpaid purchases, must be paid;
      * fee balance over FEE_BLOCK_OVER: no checkout;
      * fee balance FEE_ONE_BOOK_AT or more: one book at a time.
    The backend applies these to every checkout, so no screen can get around them.
    """
    refresh_overdue_fines(conn)
    reasons = borrow_blockers(conn, member_id)
    today = clock.today()
    limit = config.LONG_OVERDUE_DAYS

    long_overdue = conn.execute(
        f"""SELECT b.title, c.barcode, (%(today)s - l.due_date) AS days, c.replacement_cost
            FROM loans l JOIN book_copies c ON c.copy_id = l.copy_id JOIN books b ON b.book_id = c.book_id
            WHERE l.member_id = %(m)s AND {queries.OPEN_LOAN} AND l.due_date <= %(today)s - %(limit)s
            ORDER BY l.due_date""",
        {"m": member_id, "today": today, "limit": limit},
    ).fetchall()
    for r in long_overdue:
        cost = f" ({money(r['replacement_cost'])})" if r["replacement_cost"] is not None else ""
        reasons.append(f"\"{r['title']}\" ({r['barcode']}) is {r['days']} days overdue. Return it and pay its "
                       f"fines, or buy it for its replacement cost{cost}.")

    late_fines = conn.execute(
        """SELECT b.title, (l.return_date - l.due_date) AS days,
                  sum(f.amount_assessed - f.amount_paid) AS owed
           FROM fines f JOIN loans l ON l.loan_id = f.loan_id
           JOIN book_copies c ON c.copy_id = l.copy_id JOIN books b ON b.book_id = c.book_id
           WHERE l.member_id = %(m)s AND l.return_date IS NOT NULL
             AND l.return_date - l.due_date >= %(limit)s
             AND f.payment_status IN ('Unpaid', 'Partially Paid')
           GROUP BY l.loan_id, b.title, l.return_date, l.due_date""",
        {"m": member_id, "limit": limit},
    ).fetchall()
    for r in late_fines:
        reasons.append(f"\"{r['title']}\" came back {r['days']} days late. Its fines must be paid first "
                       f"({money(r['owed'])} owed).")

    unpaid_purchases = conn.execute(
        """SELECT b.title, p.price - p.amount_paid AS owed
           FROM purchases p JOIN book_copies c ON c.copy_id = p.copy_id JOIN books b ON b.book_id = c.book_id
           WHERE p.member_id = %s AND p.payment_status <> 'Paid'""",
        (member_id,),
    ).fetchall()
    for r in unpaid_purchases:
        reasons.append(f"The purchase of \"{r['title']}\" must be paid first ({money(r['owed'])} still owed).")

    balance = queries.fee_balance(conn, member_id)
    rule = checkout_rule(balance)
    if rule == "blocked":
        reasons.append(f"Fee balance is {money(balance)}. Pay it down to {money(config.FEE_BLOCK_OVER)} "
                       f"or less to check out.")
    elif rule == "one book at a time":
        out = open_loan_count(conn, member_id)
        if out:
            book_word = "the book" if out == 1 else f"all {out} books"
            reasons.append(f"Fee balance is {money(balance)} ({money(config.FEE_ONE_BOOK_AT)} or more), so only "
                           f"one book at a time. Return {book_word} already out first.")
    return reasons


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
    # Lock the member's row so two desks can't both check out while the limits are being checked.
    conn.execute("SELECT 1 FROM members WHERE member_id = %s FOR UPDATE", (member_id,))
    blockers = checkout_blockers(conn, member_id)
    if blockers:
        raise Conflict("Member can't check out: " + " ".join(blockers))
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
    if loan["loan_status"] == "Purchased":
        raise Conflict("This book was bought by the member, so the loan is closed.")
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
    # The overdue fine has been growing daily (refresh_overdue_fines); it stops
    # here, at the amount for the day the book came back.
    fine = None
    amount = overdue_fine_amount(loan["due_date"], returned)
    if amount > 0:
        existing = conn.execute(
            """SELECT f.*, EXISTS (SELECT 1 FROM fee_overrides o WHERE o.fine_id = f.fine_id) AS overridden
               FROM fines f WHERE f.loan_id = %s AND f.fine_type = 'Overdue' FOR UPDATE""",
            (loan_id,),
        ).fetchone()
        if existing is None:
            fine_id = conn.execute(
                """INSERT INTO fines (loan_id, fine_type, fine_date, amount_assessed)
                   VALUES (%s, 'Overdue', %s, %s) RETURNING fine_id""",
                (loan_id, loan["due_date"] + timedelta(days=1), amount),
            ).fetchone()["fine_id"]
        else:
            fine_id = existing["fine_id"]
            if not existing["overridden"] and existing["payment_status"] != "Waived":
                final = max(amount, existing["amount_paid"])   # never below what was already paid (no refunds)
                status = ("Unpaid" if existing["amount_paid"] == 0
                          else "Paid" if existing["amount_paid"] == final else "Partially Paid")
                conn.execute("UPDATE fines SET amount_assessed = %s, payment_status = %s WHERE fine_id = %s",
                             (final, status, fine_id))
        fine = queries.get_fine(conn, fine_id)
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


def purchase_loan(conn: Connection, loan_id: int, staff_id: int | None, pay_now: Decimal | None) -> dict:
    """The member buys a book that is LONG_OVERDUE_DAYS or more overdue, at the copy's replacement cost.

    The loan becomes Purchased and the copy Sold (trigger in schema.sql). The
    price counts toward the member's fee balance, and blocks checkout, until paid.
    pay_now records a payment at the same time (optional).
    """
    loan = _open_loan_for_update(conn, loan_id)
    _check_staff(conn, staff_id)
    today = clock.today()
    days = (today - loan["due_date"]).days
    if days < config.LONG_OVERDUE_DAYS:
        raise Conflict(f"Only a book {config.LONG_OVERDUE_DAYS} or more days overdue can be bought "
                       f"(this one is {max(days, 0)} days overdue).")
    cost = conn.execute(
        "SELECT replacement_cost FROM book_copies WHERE copy_id = %s", (loan["copy_id"],)
    ).fetchone()["replacement_cost"]
    if cost is None:
        raise Conflict("This copy has no replacement cost recorded, so it can't be sold. Set one on the copy first.")
    if pay_now is not None and pay_now > cost:
        raise Conflict(f"That is more than the price ({money(cost)}).")
    refresh_overdue_fines(conn)   # so the fines wiped below are counted at today's amount
    conn.execute("UPDATE loans SET loan_status = 'Purchased' WHERE loan_id = %s", (loan_id,))  # trigger: copy Sold
    row = conn.execute(
        """INSERT INTO purchases (loan_id, member_id, copy_id, purchase_date, price, sold_by)
           VALUES (%s, %s, %s, %s, %s, %s) RETURNING purchase_id""",
        (loan_id, loan["member_id"], loan["copy_id"], today, cost, staff_id),
    ).fetchone()
    # Buying the book wipes its unpaid fines (anything already paid stays paid: there are no refunds).
    wiped = conn.execute(
        """UPDATE fines SET payment_status = 'Waived'
           WHERE loan_id = %s AND payment_status IN ('Unpaid', 'Partially Paid')
           RETURNING fine_id, amount_assessed, amount_paid""",
        (loan_id,),
    ).fetchall()
    for f in wiped:
        conn.execute(
            """INSERT INTO fee_overrides (fine_id, staff_id, override_date, action, old_amount, new_amount, reason)
               VALUES (%s, %s, %s, 'Wiped: book purchased', %s, %s, %s)""",
            (f["fine_id"], staff_id, today, f["amount_assessed"] - f["amount_paid"], 0,
             f"The member bought the book (purchase {row['purchase_id']}), which wipes its fines."),
        )
    if pay_now:
        pay_purchase(conn, row["purchase_id"], pay_now, today)
    return {"loan": queries.get_loan(conn, loan_id), "purchase": queries.get_purchase(conn, row["purchase_id"])}


def pay_purchase(conn: Connection, purchase_id: int, amount: Decimal, payment_date: date | None) -> dict:
    purchase = conn.execute("SELECT * FROM purchases WHERE purchase_id = %s FOR UPDATE", (purchase_id,)).fetchone()
    if purchase is None:
        raise NotFound("Purchase", purchase_id)
    if purchase["payment_status"] == "Paid":
        raise Conflict("This purchase is already paid.")
    owed = purchase["price"] - purchase["amount_paid"]
    if amount > owed:
        raise Conflict(f"That is more than the {owed:.2f} still owed.")
    paid_on = payment_date or clock.today()
    if paid_on < purchase["purchase_date"]:
        raise Conflict("The payment date can't be before the purchase date.")
    new_paid = purchase["amount_paid"] + amount
    status = "Paid" if new_paid == purchase["price"] else "Partially Paid"
    conn.execute(
        "UPDATE purchases SET amount_paid = %s, payment_status = %s, payment_date = %s WHERE purchase_id = %s",
        (new_paid, status, paid_on, purchase_id),
    )
    return queries.get_purchase(conn, purchase_id)


# --- Fines -------------------------------------------------------------------

def pay_fine(conn: Connection, fine_id: int, amount: Decimal, payment_date: date | None) -> dict:
    refresh_overdue_fines(conn)   # pay against today's amount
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


# --- Supervisor overrides ----------------------------------------------------
# Only an Active staff member marked is_supervisor may change or waive a fee,
# and only with a written reason. Each change is recorded in fee_overrides.

def _require_supervisor(conn: Connection, staff_id: int, reason: str) -> str:
    row = conn.execute("SELECT staff_status, is_supervisor FROM staff WHERE staff_id = %s", (staff_id,)).fetchone()
    if row is None:
        raise NotFound("Staff member", staff_id)
    if row["staff_status"] != "Active" or not row["is_supervisor"]:
        raise Conflict(f"Staff member {staff_id} is not an active supervisor, so they can't override fees.")
    reason = (reason or "").strip()
    if not reason:
        raise Invalid("A reason (justification) is required to override a fee.")
    return reason


def _status(amount_paid: Decimal, amount: Decimal) -> str:
    if amount_paid == 0:
        return "Unpaid"
    return "Paid" if amount_paid >= amount else "Partially Paid"


def _record_override(conn: Connection, *, fine_id=None, purchase_id=None, staff_id, action, old, new, reason) -> None:
    conn.execute(
        """INSERT INTO fee_overrides (fine_id, purchase_id, staff_id, override_date, action,
                                      old_amount, new_amount, reason)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
        (fine_id, purchase_id, staff_id, clock.today(), action, old, new, reason),
    )


def waive_fine(conn: Connection, fine_id: int, staff_id: int, reason: str) -> dict:
    """A supervisor forgives what is still owed on a fine (anything already paid stays recorded)."""
    reason = _require_supervisor(conn, staff_id, reason)
    refresh_overdue_fines(conn)
    fine = conn.execute("SELECT * FROM fines WHERE fine_id = %s FOR UPDATE", (fine_id,)).fetchone()
    if fine is None:
        raise NotFound("Fine", fine_id)
    if fine["payment_status"] in ("Paid", "Waived"):
        raise Conflict(f"This fine is already {fine['payment_status']}.")
    conn.execute("UPDATE fines SET payment_status = 'Waived' WHERE fine_id = %s", (fine_id,))
    _record_override(conn, fine_id=fine_id, staff_id=staff_id, action="Waived",
                     old=fine["amount_assessed"] - fine["amount_paid"], new=Decimal("0"), reason=reason)
    return queries.get_fine(conn, fine_id)


def override_fine(conn: Connection, fine_id: int, staff_id: int, new_amount: Decimal, reason: str) -> dict:
    """A supervisor sets a fine to a new amount. It then stops growing daily."""
    reason = _require_supervisor(conn, staff_id, reason)
    refresh_overdue_fines(conn)
    fine = conn.execute("SELECT * FROM fines WHERE fine_id = %s FOR UPDATE", (fine_id,)).fetchone()
    if fine is None:
        raise NotFound("Fine", fine_id)
    if fine["payment_status"] == "Waived":
        raise Conflict("This fine is already Waived.")
    if new_amount < fine["amount_paid"]:
        raise Conflict(f"{money(fine['amount_paid'])} has already been paid, and there are no refunds, "
                       f"so the new amount can't be lower than that.")
    conn.execute("UPDATE fines SET amount_assessed = %s, payment_status = %s WHERE fine_id = %s",
                 (new_amount, _status(fine["amount_paid"], new_amount), fine_id))
    _record_override(conn, fine_id=fine_id, staff_id=staff_id, action="Changed amount",
                     old=fine["amount_assessed"], new=new_amount, reason=reason)
    return queries.get_fine(conn, fine_id)


def override_purchase(conn: Connection, purchase_id: int, staff_id: int, new_price: Decimal, reason: str) -> dict:
    """A supervisor sets a purchase to a new price (e.g. a discount)."""
    reason = _require_supervisor(conn, staff_id, reason)
    purchase = conn.execute("SELECT * FROM purchases WHERE purchase_id = %s FOR UPDATE", (purchase_id,)).fetchone()
    if purchase is None:
        raise NotFound("Purchase", purchase_id)
    if new_price < purchase["amount_paid"]:
        raise Conflict(f"{money(purchase['amount_paid'])} has already been paid, and there are no refunds, "
                       f"so the new price can't be lower than that.")
    conn.execute("UPDATE purchases SET price = %s, payment_status = %s WHERE purchase_id = %s",
                 (new_price, _status(purchase["amount_paid"], new_price), purchase_id))
    _record_override(conn, purchase_id=purchase_id, staff_id=staff_id, action="Changed amount",
                     old=purchase["price"], new=new_price, reason=reason)
    return queries.get_purchase(conn, purchase_id)
