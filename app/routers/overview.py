"""Health check, the library rules, and dashboard numbers."""
from fastapi import APIRouter

from app import circulation, clock, config, db, queries
from app.models import Rules, Stats

router = APIRouter(tags=["Overview"])


@router.get("/health")
def health():
    """{"status": "ok"} when the API is up and can reach the database."""
    with db.connection() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok"}


@router.get("/rules", response_model=Rules)
def rules():
    """The lending rules, so screens can show them ("Due in 21 days") without hard-coding."""
    return {
        "loan_days": config.LOAN_DAYS,
        "max_renewals": config.MAX_RENEWALS,
        "fee_one_book_at": float(config.FEE_ONE_BOOK_AT),
        "fee_block_over": float(config.FEE_BLOCK_OVER),
        "long_overdue_days": config.LONG_OVERDUE_DAYS,
        "fine_per_day": float(config.FINE_PER_DAY),
        "fine_cap": float(config.FINE_CAP),
        "hold_pickup_days": config.HOLD_PICKUP_DAYS,
        "fines_update": "daily: an overdue book's fine grows each day it is out, and counts in the fee balance at once",
        "today": clock.today(),
    }


@router.get("/stats", response_model=Stats)
def stats():
    """Counts for a dashboard / home screen."""
    today = clock.today()
    with db.connection() as conn:
        circulation.refresh_overdue_fines(conn)
        one = lambda q, p=None: conn.execute(q, p).fetchone()["n"]  # noqa: E731
        return {
            "books": one("SELECT count(*) AS n FROM books"),
            "authors": one("SELECT count(*) AS n FROM authors"),
            "copies": one("SELECT count(*) AS n FROM book_copies"),
            "copies_by_status": {r["copy_status"]: r["n"] for r in conn.execute(
                "SELECT copy_status, count(*) AS n FROM book_copies GROUP BY copy_status ORDER BY copy_status")},
            "members": one("SELECT count(*) AS n FROM members"),
            "members_by_status": {r["member_status"]: r["n"] for r in conn.execute(
                "SELECT member_status, count(*) AS n FROM members GROUP BY member_status ORDER BY member_status")},
            "open_loans": one(f"SELECT count(*) AS n FROM loans l WHERE {queries.OPEN_LOAN}"),
            "overdue_loans": one(f"SELECT count(*) AS n FROM loans l WHERE {queries.OPEN_LOAN} AND l.due_date < %s",
                                 (today,)),
            "long_overdue_loans": one(f"SELECT count(*) AS n FROM loans l WHERE {queries.OPEN_LOAN} "
                                      "AND l.due_date <= %s - %s", (today, config.LONG_OVERDUE_DAYS)),
            "unpaid_fines_total": float(one(
                "SELECT COALESCE(sum(amount_assessed - amount_paid), 0) AS n FROM fines "
                "WHERE payment_status IN ('Unpaid', 'Partially Paid')")),
            "unpaid_purchases_total": float(one(
                "SELECT COALESCE(sum(price - amount_paid), 0) AS n FROM purchases WHERE payment_status <> 'Paid'")),
            "waiting_reservations": one("SELECT count(*) AS n FROM reservations WHERE reservation_status = 'Waiting'"),
            "ready_for_pickup": one(
                "SELECT count(*) AS n FROM reservations WHERE reservation_status = 'Ready for Pickup'"),
        }
