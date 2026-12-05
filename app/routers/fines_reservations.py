"""Fines and reservations (holds)."""
from decimal import Decimal

from fastapi import APIRouter, Depends

from app import circulation, clock, db, queries
from app.errors import Conflict, Invalid, NotFound
from app.models import (ExpireResult, FeeOverride, Fine, FineIn, FineType, OverrideIn, Page, PaymentIn,
                        PaymentStatus, Purchase, PurchaseStatus, Reservation, ReservationIn, ReservationStatus,
                        WaiveIn)
from app.queries import Paging

router = APIRouter()


def _money(value: float) -> Decimal:
    amount = Decimal(str(value))
    if amount != amount.quantize(Decimal("0.01")):
        raise Invalid("Amounts can have at most two decimal places.")
    return amount


# --- Fines ---------------------------------------------------------------------

@router.get("/fines", response_model=Page[Fine], tags=["Fines"])
def list_fines(
    status: PaymentStatus | None = None,
    unpaid_only: bool = False,
    fine_type: FineType | None = None,
    member_id: int | None = None,
    loan_id: int | None = None,
    paging: Paging = Depends(),
):
    cond, params = [], {}
    if status:
        cond.append("f.payment_status = %(status)s")
        params["status"] = status
    if unpaid_only:
        cond.append("f.payment_status IN ('Unpaid', 'Partially Paid')")
    if fine_type:
        cond.append("f.fine_type = %(fine_type)s")
        params["fine_type"] = fine_type
    if member_id is not None:
        cond.append("l.member_id = %(member_id)s")
        params["member_id"] = member_id
    if loan_id is not None:
        cond.append("f.loan_id = %(loan_id)s")
        params["loan_id"] = loan_id
    with db.connection() as conn:
        circulation.refresh_overdue_fines(conn)
        return queries.paged(conn, queries.FINE_SELECT, queries.FINE_FROM + queries.where(cond),
                             "f.fine_date DESC, f.fine_id DESC", params, paging)


@router.get("/fines/{fine_id}", response_model=Fine, tags=["Fines"])
def get_fine(fine_id: int):
    with db.connection() as conn:
        circulation.refresh_overdue_fines(conn)
        fine = queries.get_fine(conn, fine_id)
    if fine is None:
        raise NotFound("Fine", fine_id)
    return fine


@router.post("/fines", response_model=Fine, status_code=201, tags=["Fines"])
def create_fine(body: FineIn):
    """Charge a fine by hand, e.g. a Damaged Book fine when a copy comes back torn.

    Overdue fines are charged automatically (they grow daily while a book is
    overdue) and Lost Book fines by marking a loan lost.
    """
    amount = _money(body.amount_assessed)
    with db.connection() as conn:
        loan = conn.execute("SELECT checkout_date FROM loans WHERE loan_id = %s", (body.loan_id,)).fetchone()
        if loan is None:
            raise NotFound("Loan", body.loan_id)
        fine_date = body.fine_date or clock.today()
        if fine_date < loan["checkout_date"]:
            raise Conflict("The fine date can't be before the loan's checkout date.")
        fine_id = conn.execute(
            "INSERT INTO fines (loan_id, fine_type, fine_date, amount_assessed) VALUES (%s, %s, %s, %s) RETURNING fine_id",
            (body.loan_id, body.fine_type, fine_date, amount),
        ).fetchone()["fine_id"]
        return queries.get_fine(conn, fine_id)


@router.post("/fines/{fine_id}/payments", response_model=Fine, tags=["Fines"])
def pay_fine(fine_id: int, body: PaymentIn):
    """Record a payment. Part payments are allowed; you can't pay more than is owed."""
    amount = _money(body.amount)
    with db.connection() as conn:
        return circulation.pay_fine(conn, fine_id, amount, body.payment_date)


@router.post("/fines/{fine_id}/waive", response_model=Fine, tags=["Fines"])
def waive_fine(fine_id: int, body: WaiveIn):
    """Supervisor only: forgive what is still owed, with a written reason.

    `staff_id` must be an Active supervisor (409 otherwise); `reason` is
    required. Anything already paid stays recorded. Logged in /fee-overrides.
    """
    with db.connection() as conn:
        return circulation.waive_fine(conn, fine_id, body.staff_id, body.reason)


@router.post("/fines/{fine_id}/override", response_model=Fine, tags=["Fines"])
def override_fine(fine_id: int, body: OverrideIn):
    """Supervisor only: set a fine to a new amount, with a written reason.

    The fine then stops growing daily. It can't go below what was already
    paid (no refunds). Logged in /fee-overrides.
    """
    amount = _money(body.new_amount)
    with db.connection() as conn:
        return circulation.override_fine(conn, fine_id, body.staff_id, amount, body.reason)


@router.get("/fee-overrides", response_model=Page[FeeOverride], tags=["Fines"])
def list_fee_overrides(member_id: int | None = None, fine_id: int | None = None, purchase_id: int | None = None,
                       staff_id: int | None = None, paging: Paging = Depends()):
    """The audit trail: every fee a supervisor changed or waived (with the reason), and fines wiped by a purchase."""
    cond, params = [], {}
    for key, column in (("member_id", "COALESCE(fl.member_id, p.member_id)"), ("fine_id", "o.fine_id"),
                        ("purchase_id", "o.purchase_id"), ("staff_id", "o.staff_id")):
        value = {"member_id": member_id, "fine_id": fine_id, "purchase_id": purchase_id, "staff_id": staff_id}[key]
        if value is not None:
            cond.append(f"{column} = %({key})s")
            params[key] = value
    with db.connection() as conn:
        return queries.paged(conn, queries.OVERRIDE_SELECT, queries.OVERRIDE_FROM + queries.where(cond),
                             "o.override_date DESC, o.override_id DESC", params, paging)


# --- Purchases -----------------------------------------------------------------
# A purchase is made with POST /loans/{loan_id}/purchase (see loans.py).

@router.get("/purchases", response_model=Page[Purchase], tags=["Purchases"])
def list_purchases(
    status: PurchaseStatus | None = None,
    unpaid_only: bool = False,
    member_id: int | None = None,
    paging: Paging = Depends(),
):
    """Books bought by members (newest first)."""
    cond, params = [], {}
    if status:
        cond.append("p.payment_status = %(status)s")
        params["status"] = status
    if unpaid_only:
        cond.append("p.payment_status <> 'Paid'")
    if member_id is not None:
        cond.append("p.member_id = %(member_id)s")
        params["member_id"] = member_id
    with db.connection() as conn:
        return queries.paged(conn, queries.PURCHASE_SELECT, queries.PURCHASE_FROM + queries.where(cond),
                             "p.purchase_date DESC, p.purchase_id DESC", params, paging)


@router.get("/purchases/{purchase_id}", response_model=Purchase, tags=["Purchases"])
def get_purchase(purchase_id: int):
    with db.connection() as conn:
        purchase = queries.get_purchase(conn, purchase_id)
    if purchase is None:
        raise NotFound("Purchase", purchase_id)
    return purchase


@router.post("/purchases/{purchase_id}/payments", response_model=Purchase, tags=["Purchases"])
def pay_purchase(purchase_id: int, body: PaymentIn):
    """Record a payment toward a purchase. Part payments are allowed; you can't pay more than is owed."""
    amount = _money(body.amount)
    with db.connection() as conn:
        return circulation.pay_purchase(conn, purchase_id, amount, body.payment_date)


@router.post("/purchases/{purchase_id}/override", response_model=Purchase, tags=["Purchases"])
def override_purchase(purchase_id: int, body: OverrideIn):
    """Supervisor only: set a purchase to a new price (e.g. a discount), with a written reason.

    It can't go below what was already paid (no refunds). Logged in /fee-overrides.
    """
    amount = _money(body.new_amount)
    with db.connection() as conn:
        return circulation.override_purchase(conn, purchase_id, body.staff_id, amount, body.reason)


# --- Reservations --------------------------------------------------------------

@router.get("/reservations", response_model=Page[Reservation], tags=["Reservations"])
def list_reservations(
    status: ReservationStatus | None = None,
    open_only: bool = False,
    member_id: int | None = None,
    book_id: int | None = None,
    paging: Paging = Depends(),
):
    cond, params = [], {}
    if status:
        cond.append("r.reservation_status = %(status)s")
        params["status"] = status
    if open_only:
        cond.append("r.reservation_status IN ('Waiting', 'Ready for Pickup')")
    if member_id is not None:
        cond.append("r.member_id = %(member_id)s")
        params["member_id"] = member_id
    if book_id is not None:
        cond.append("r.book_id = %(book_id)s")
        params["book_id"] = book_id
    with db.connection() as conn:
        return queries.paged(conn, queries.RESERVATION_SELECT, queries.RESERVATION_FROM + queries.where(cond),
                             "r.reservation_date DESC, r.reservation_id DESC", params, paging)


@router.get("/reservations/{reservation_id}", response_model=Reservation, tags=["Reservations"])
def get_reservation(reservation_id: int):
    with db.connection() as conn:
        res = queries.get_reservation(conn, reservation_id)
    if res is None:
        raise NotFound("Reservation", reservation_id)
    return res


@router.post("/reservations", response_model=Reservation, status_code=201, tags=["Reservations"])
def place_reservation(body: ReservationIn):
    """Put a member in the queue for a title.

    If a copy is on the shelf right now, it is set aside at once and the
    reservation comes back as Ready for Pickup (7 days to collect). Otherwise
    it is Waiting, with its queue_position.
    """
    with db.connection() as conn:
        return circulation.place_reservation(conn, body.member_id, body.book_id)


@router.post("/reservations/{reservation_id}/cancel", response_model=Reservation, tags=["Reservations"])
def cancel_reservation(reservation_id: int):
    """Cancel a Waiting or Ready for Pickup reservation. A held copy goes to the next person, or back on the shelf."""
    with db.connection() as conn:
        return circulation.cancel_reservation(conn, reservation_id)


@router.post("/reservations/expire", response_model=ExpireResult, tags=["Reservations"])
def expire_reservations():
    """Expire Ready-for-Pickup holds whose pickup date has passed. The API also does this when it starts."""
    with db.connection() as conn:
        ids = circulation.expire_uncollected_holds(conn)
        return {"expired": len(ids), "reservations": [queries.get_reservation(conn, i) for i in ids]}
