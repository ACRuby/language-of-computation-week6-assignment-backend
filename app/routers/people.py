"""Members (with their memberships) and staff."""
from datetime import timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Query

from app import circulation, clock, config, db, queries
from app.errors import Conflict, NotFound
from app.models import (Fine, Loan, Member, MemberDetail, MemberIn, Membership, MembershipIn, MembershipUpdate,
                        MemberStatus, MemberUpdate, Page, Purchase, Reservation, Staff, StaffIn, StaffStatus,
                        StaffUpdate)
from app.queries import Paging
from app.routers.loans import loan_filters

router = APIRouter()

MEMBER_COLUMNS = """member_id, first_name, last_name, email, phone, street_address, city, state,
                    postal_code, date_registered, member_status"""


def _member_detail(conn, member_id: int) -> dict:
    member = conn.execute(f"SELECT {MEMBER_COLUMNS} FROM members WHERE member_id = %s", (member_id,)).fetchone()
    if member is None:
        raise NotFound("Member", member_id)
    circulation.refresh_overdue_fines(conn)   # balances include today's overdue fines
    today = clock.today()
    counts = conn.execute(
        f"""SELECT
              (SELECT count(*)::int FROM loans l WHERE l.member_id = %(m)s AND {queries.OPEN_LOAN}) AS open_loans,
              (SELECT count(*)::int FROM loans l WHERE l.member_id = %(m)s AND {queries.OPEN_LOAN}
                                                   AND l.due_date < %(today)s) AS overdue_loans,
              (SELECT count(*)::int FROM loans l WHERE l.member_id = %(m)s AND {queries.OPEN_LOAN}
                                                   AND l.due_date <= %(today)s - %(days)s) AS long_overdue_loans,
              (SELECT count(*)::int FROM reservations r WHERE r.member_id = %(m)s
                 AND r.reservation_status IN ('Waiting', 'Ready for Pickup')) AS open_reservations""",
        {"m": member_id, "today": today, "days": config.LONG_OVERDUE_DAYS},
    ).fetchone()
    balance = queries.fee_balance(conn, member_id)
    blockers = circulation.checkout_blockers(conn, member_id)
    return {**member, **counts, "current_membership": queries.current_membership(conn, member_id),
            "balance_due": float(balance), "checkout_rule": circulation.checkout_rule(balance),
            "can_borrow": not blockers, "borrow_blockers": blockers}


def _new_membership(conn, member_id: int, body: MembershipIn) -> int:
    start = body.start_date or clock.today()
    if body.expiration_date is not None:
        end = body.expiration_date
    else:
        try:
            end = start.replace(year=start.year + 1) - timedelta(days=1)
        except ValueError:   # started on 29 February
            end = start.replace(year=start.year + 1, day=28)
    if end < start:
        raise Conflict("The expiration date can't be before the start date.")
    status = "Active" if end >= clock.today() else "Expired"
    return conn.execute(   # free: a public library has no membership fees
        """INSERT INTO memberships (member_id, membership_type, start_date, expiration_date, membership_status)
           VALUES (%s, %s, %s, %s, %s) RETURNING membership_id""",
        (member_id, body.membership_type, start, end, status),
    ).fetchone()["membership_id"]


# --- Members -------------------------------------------------------------------

@router.get("/members", response_model=Page[Member], tags=["Members"])
def list_members(
    q: str | None = Query(None, description="Search name, email or phone"),
    status: MemberStatus | None = None,
    paging: Paging = Depends(),
):
    cond, params = [], {}
    if q:
        cond.append("""(concat_ws(' ', first_name, last_name) ILIKE %(q)s OR email ILIKE %(q)s
                        OR phone ILIKE %(q)s OR member_id::text = %(q_exact)s)""")
        params["q"] = f"%{q.strip()}%"
        params["q_exact"] = q.strip()
    if status:
        cond.append("member_status = %(status)s")
        params["status"] = status
    with db.connection() as conn:
        return queries.paged(conn, f"SELECT {MEMBER_COLUMNS}", "FROM members " + queries.where(cond),
                             "lower(last_name), lower(first_name), member_id", params, paging)


@router.get("/members/{member_id}", response_model=MemberDetail, tags=["Members"])
def get_member(member_id: int):
    """One member, plus whether they can borrow right now and why not."""
    with db.connection() as conn:
        return _member_detail(conn, member_id)


@router.post("/members", response_model=MemberDetail, status_code=201, tags=["Members"])
def create_member(body: MemberIn):
    fields = body.model_dump(exclude={"membership_type"})
    with db.connection() as conn:
        member_id = conn.execute(
            """INSERT INTO members (first_name, last_name, email, phone, street_address, city, state, postal_code,
                                    date_registered)
               VALUES (%(first_name)s, %(last_name)s, %(email)s, %(phone)s, %(street_address)s, %(city)s,
                       %(state)s, %(postal_code)s, %(today)s)
               RETURNING member_id""",
            {**fields, "today": clock.today()},
        ).fetchone()["member_id"]
        if body.membership_type:
            _new_membership(conn, member_id, MembershipIn(membership_type=body.membership_type))
        return _member_detail(conn, member_id)


@router.patch("/members/{member_id}", response_model=MemberDetail, tags=["Members"])
def update_member(member_id: int, body: MemberUpdate):
    """Change contact details, or set member_status (Active, Inactive, Suspended, Expired).

    Members are never deleted, because their loans and fines are history;
    set them Inactive instead.
    """
    changes = body.model_dump(exclude_unset=True)
    for key in ("first_name", "last_name", "member_status"):
        if key in changes and changes[key] is None:
            raise Conflict(f"{key} can't be empty.")
    with db.connection() as conn:
        if conn.execute("SELECT 1 FROM members WHERE member_id = %s FOR UPDATE", (member_id,)).fetchone() is None:
            raise NotFound("Member", member_id)
        db.update_row(conn, "members", "member_id", member_id, changes)
        return _member_detail(conn, member_id)


def _require_member(conn, member_id: int) -> None:
    if conn.execute("SELECT 1 FROM members WHERE member_id = %s", (member_id,)).fetchone() is None:
        raise NotFound("Member", member_id)


@router.get("/members/{member_id}/loans", response_model=Page[Loan], tags=["Members"])
def member_loans(member_id: int, status: Literal["open", "overdue", "returned", "lost", "all"] = "open",
                 paging: Paging = Depends()):
    with db.connection() as conn:
        _require_member(conn, member_id)
        cond, params = loan_filters(status)
        cond.append("l.member_id = %(member_id)s")
        params["member_id"] = member_id
        return queries.paged(conn, queries.LOAN_SELECT, queries.LOAN_FROM + queries.where(cond),
                             "l.checkout_date DESC, l.loan_id DESC", params, paging)


@router.get("/members/{member_id}/fines", response_model=Page[Fine], tags=["Members"])
def member_fines(member_id: int, unpaid_only: bool = False, paging: Paging = Depends()):
    cond = ["l.member_id = %(member_id)s"]
    if unpaid_only:
        cond.append("f.payment_status IN ('Unpaid', 'Partially Paid')")
    with db.connection() as conn:
        _require_member(conn, member_id)
        circulation.refresh_overdue_fines(conn)
        return queries.paged(conn, queries.FINE_SELECT, queries.FINE_FROM + queries.where(cond),
                             "f.fine_date DESC, f.fine_id DESC", {"member_id": member_id}, paging)


@router.get("/members/{member_id}/purchases", response_model=Page[Purchase], tags=["Members"])
def member_purchases(member_id: int, unpaid_only: bool = False, paging: Paging = Depends()):
    """Books the member bought (because they were 90 or more days overdue)."""
    cond = ["p.member_id = %(member_id)s"]
    if unpaid_only:
        cond.append("p.payment_status <> 'Paid'")
    with db.connection() as conn:
        _require_member(conn, member_id)
        return queries.paged(conn, queries.PURCHASE_SELECT, queries.PURCHASE_FROM + queries.where(cond),
                             "p.purchase_date DESC, p.purchase_id DESC", {"member_id": member_id}, paging)


@router.get("/members/{member_id}/reservations", response_model=Page[Reservation], tags=["Members"])
def member_reservations(member_id: int, open_only: bool = False, paging: Paging = Depends()):
    cond = ["r.member_id = %(member_id)s"]
    if open_only:
        cond.append("r.reservation_status IN ('Waiting', 'Ready for Pickup')")
    with db.connection() as conn:
        _require_member(conn, member_id)
        return queries.paged(conn, queries.RESERVATION_SELECT, queries.RESERVATION_FROM + queries.where(cond),
                             "r.reservation_date DESC, r.reservation_id DESC", {"member_id": member_id}, paging)


# --- Memberships ---------------------------------------------------------------

@router.get("/members/{member_id}/memberships", response_model=list[Membership], tags=["Memberships"])
def member_memberships(member_id: int):
    """Every membership period the member has had, newest first."""
    with db.connection() as conn:
        _require_member(conn, member_id)
        return conn.execute(
            f"SELECT {queries.MEMBERSHIP_COLUMNS} FROM memberships WHERE member_id = %s "
            "ORDER BY start_date DESC, membership_id DESC",
            (member_id,),
        ).fetchall()


@router.post("/members/{member_id}/memberships", response_model=Membership, status_code=201, tags=["Memberships"])
def add_membership(member_id: int, body: MembershipIn):
    """Start or renew a membership. Renewing adds a new period; old ones are kept as history."""
    with db.connection() as conn:
        _require_member(conn, member_id)
        membership_id = _new_membership(conn, member_id, body)
        return conn.execute(f"SELECT {queries.MEMBERSHIP_COLUMNS} FROM memberships WHERE membership_id = %s",
                            (membership_id,)).fetchone()


@router.patch("/memberships/{membership_id}", response_model=Membership, tags=["Memberships"])
def update_membership(membership_id: int, body: MembershipUpdate):
    changes = body.model_dump(exclude_unset=True)
    for key in ("membership_status",):
        if key in changes and changes[key] is None:
            raise Conflict(f"{key} can't be empty.")
    with db.connection() as conn:
        if conn.execute("SELECT 1 FROM memberships WHERE membership_id = %s FOR UPDATE",
                        (membership_id,)).fetchone() is None:
            raise NotFound("Membership", membership_id)
        db.update_row(conn, "memberships", "membership_id", membership_id, changes)
        return conn.execute(f"SELECT {queries.MEMBERSHIP_COLUMNS} FROM memberships WHERE membership_id = %s",
                            (membership_id,)).fetchone()


# --- Staff ---------------------------------------------------------------------

STAFF_COLUMNS = "staff_id, first_name, last_name, email, job_title, hire_date, staff_status, is_supervisor"


def _get_staff(conn, staff_id: int) -> dict:
    row = conn.execute(f"SELECT {STAFF_COLUMNS} FROM staff WHERE staff_id = %s", (staff_id,)).fetchone()
    if row is None:
        raise NotFound("Staff member", staff_id)
    return row


@router.get("/staff", response_model=list[Staff], tags=["Staff"])
def list_staff(status: StaffStatus | None = None):
    """All staff (a short list, not paged). ?status=Active for the desk's staff picker."""
    with db.connection() as conn:
        if status:
            return conn.execute(f"SELECT {STAFF_COLUMNS} FROM staff WHERE staff_status = %s ORDER BY last_name, first_name",
                                (status,)).fetchall()
        return conn.execute(f"SELECT {STAFF_COLUMNS} FROM staff ORDER BY last_name, first_name").fetchall()


@router.get("/staff/{staff_id}", response_model=Staff, tags=["Staff"])
def get_staff(staff_id: int):
    with db.connection() as conn:
        return _get_staff(conn, staff_id)


@router.post("/staff", response_model=Staff, status_code=201, tags=["Staff"])
def create_staff(body: StaffIn):
    with db.connection() as conn:
        staff_id = conn.execute(
            """INSERT INTO staff (first_name, last_name, email, job_title, hire_date, staff_status, is_supervisor)
               VALUES (%(first_name)s, %(last_name)s, %(email)s, %(job_title)s, %(hire_date)s, %(staff_status)s,
                       %(is_supervisor)s)
               RETURNING staff_id""",
            body.model_dump(),
        ).fetchone()["staff_id"]
        return _get_staff(conn, staff_id)


@router.patch("/staff/{staff_id}", response_model=Staff, tags=["Staff"])
def update_staff(staff_id: int, body: StaffUpdate):
    """Change details, or set staff_status to Inactive when someone leaves (staff are never deleted)."""
    changes = body.model_dump(exclude_unset=True)
    for key in ("first_name", "last_name", "staff_status"):
        if key in changes and changes[key] is None:
            raise Conflict(f"{key} can't be empty.")
    with db.connection() as conn:
        _get_staff(conn, staff_id)
        db.update_row(conn, "staff", "staff_id", staff_id, changes)
        return _get_staff(conn, staff_id)
