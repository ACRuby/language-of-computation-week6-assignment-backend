"""Loans: checkout, return, renew, mark lost."""
from typing import Literal

from fastapi import APIRouter, Depends

from app import circulation, clock, db, queries
from app.errors import NotFound
from app.models import CheckoutIn, Loan, LoanDetail, LostResult, Page, ReturnIn, ReturnResult, StaffAction
from app.queries import Paging

router = APIRouter(tags=["Loans"])

LoanFilter = Literal["open", "overdue", "returned", "lost", "all"]


def loan_filters(status: LoanFilter) -> tuple[list[str], dict]:
    params = {"today": clock.today()}
    cond = {
        "open": [queries.OPEN_LOAN],
        "overdue": [queries.OPEN_LOAN, "l.due_date < %(today)s"],
        "returned": ["l.return_date IS NOT NULL"],
        "lost": ["l.loan_status = 'Lost'"],
        "all": [],
    }[status]
    return list(cond), params


@router.get("/loans", response_model=Page[Loan])
def list_loans(
    status: LoanFilter = "open",
    member_id: int | None = None,
    book_id: int | None = None,
    copy_id: int | None = None,
    paging: Paging = Depends(),
):
    """Loans, newest first. status=open (default) means still out, including overdue ones.

    status=overdue lists the most overdue first.
    """
    cond, params = loan_filters(status)
    filters = {"member_id": member_id, "book_id": book_id, "copy_id": copy_id}
    columns = {"member_id": "l.member_id", "book_id": "c.book_id", "copy_id": "l.copy_id"}
    for key, value in filters.items():
        column = columns[key]
        if value is not None:
            cond.append(f"{column} = %({key})s")
            params[key] = value
    order = "l.due_date, l.loan_id" if status == "overdue" else "l.checkout_date DESC, l.loan_id DESC"
    with db.connection() as conn:
        return queries.paged(conn, queries.LOAN_SELECT, queries.LOAN_FROM + queries.where(cond), order, params, paging)


@router.get("/loans/{loan_id}", response_model=LoanDetail)
def get_loan(loan_id: int):
    with db.connection() as conn:
        loan = queries.get_loan(conn, loan_id)
        if loan is None:
            raise NotFound("Loan", loan_id)
        loan["fines"] = conn.execute(f"{queries.FINE_SELECT} {queries.FINE_FROM} WHERE f.loan_id = %s ORDER BY f.fine_id",
                                     (loan_id,)).fetchall()
        return loan


@router.post("/loans", response_model=Loan, status_code=201)
def checkout(body: CheckoutIn):
    """Check a copy out to a member. Send copy_id or barcode.

    Refused (409) when: the member isn't Active or has no current membership;
    they already have 5 books out; the copy isn't on the shelf; or the copy is
    held for someone else's reservation. If the copy is held for THIS member,
    their reservation becomes Fulfilled. Due date = today + 21 days.
    """
    with db.connection() as conn:
        return circulation.checkout(conn, body.member_id, body.copy_id, body.barcode, body.staff_id)


@router.post("/loans/{loan_id}/return", response_model=ReturnResult)
def return_loan(loan_id: int, body: ReturnIn | None = None):
    """Check a copy back in.

    If it is late, an overdue fine is charged ($0.25 a day, at most $10). If
    someone is waiting for the title, the copy is set aside for them (it
    becomes Reserved and their reservation Ready for Pickup).
    """
    body = body or ReturnIn()
    with db.connection() as conn:
        return circulation.return_loan(conn, loan_id, body.staff_id, body.return_date)


@router.post("/loans/{loan_id}/renew", response_model=Loan)
def renew_loan(loan_id: int):
    """Add 21 days to the due date. At most 2 renewals, and not if someone is waiting for the title."""
    with db.connection() as conn:
        return circulation.renew_loan(conn, loan_id)


@router.post("/loans/{loan_id}/lost", response_model=LostResult)
def mark_lost(loan_id: int, body: StaffAction | None = None):
    """The borrower lost the book. The copy becomes Lost and a Lost Book fine for its replacement cost is charged."""
    body = body or StaffAction()
    with db.connection() as conn:
        return circulation.mark_lost(conn, loan_id, body.staff_id)
