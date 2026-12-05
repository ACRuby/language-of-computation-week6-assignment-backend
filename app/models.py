"""The shapes of the JSON the API accepts and returns.

FastAPI uses these classes three ways: to check incoming JSON (a missing title
or a negative page count is refused with 422 before our code runs), to shape
outgoing JSON, and to draw the interactive docs at http://localhost:8000/docs.

Naming: "...In" is what you send to create something; "...Update" is what you
send to change it (every field optional, only the fields you send change);
the plain name is what comes back.
"""
from datetime import date
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, EmailStr, Field

T = TypeVar("T")

CopyStatus = Literal["Available", "On Loan", "Lost", "Damaged", "In Repair", "Reserved", "Sold"]
MemberStatus = Literal["Active", "Inactive", "Suspended", "Expired"]
StaffStatus = Literal["Active", "Inactive"]
MembershipType = Literal["Adult", "Senior", "Student", "Child", "Family", "Free Community Membership"]
MembershipStatus = Literal["Active", "Expired", "Suspended", "Cancelled"]
LoanStatus = Literal["Checked Out", "Overdue", "Returned", "Lost", "Purchased"]
PurchaseStatus = Literal["Unpaid", "Partially Paid", "Paid"]
CheckoutRule = Literal["no limit", "one book at a time", "blocked"]
FineType = Literal["Overdue", "Lost Book", "Damaged Book", "Other"]
PaymentStatus = Literal["Unpaid", "Partially Paid", "Paid", "Waived"]
ReservationStatus = Literal["Waiting", "Ready for Pickup", "Fulfilled", "Cancelled", "Expired"]


class Strict(BaseModel):
    # Refuse fields we don't know, so a typo like "titel" is an error, not silently ignored.
    model_config = ConfigDict(extra="forbid")


class Page(BaseModel, Generic[T]):
    """One page of a list. Ask for the next with ?page=2."""
    items: list[T]
    total: int = Field(description="How many results there are across all pages")
    page: int
    page_size: int
    pages: int


# --- Small references embedded in other records --------------------------------

class AuthorRef(BaseModel):
    author_id: int
    name: str


class CategoryRef(BaseModel):
    category_id: int
    category_name: str


class PublisherRef(BaseModel):
    publisher_id: int
    publisher_name: str


# --- Categories, publishers, authors -------------------------------------------

class CategoryIn(Strict):
    category_name: str = Field(min_length=1)
    description: str | None = None


class CategoryUpdate(Strict):
    category_name: str | None = Field(default=None, min_length=1)
    description: str | None = None


class Category(BaseModel):
    category_id: int
    category_name: str
    description: str | None
    book_count: int


class PublisherIn(Strict):
    publisher_name: str = Field(min_length=1)
    city: str | None = None
    state: str | None = None
    country: str | None = None
    website: str | None = None


class PublisherUpdate(Strict):
    publisher_name: str | None = Field(default=None, min_length=1)
    city: str | None = None
    state: str | None = None
    country: str | None = None
    website: str | None = None


class Publisher(BaseModel):
    publisher_id: int
    publisher_name: str
    city: str | None
    state: str | None
    country: str | None
    website: str | None
    book_count: int


class AuthorIn(Strict):
    first_name: str | None = None
    last_name: str | None = None
    birth_year: int | None = None
    death_year: int | None = None
    nationality: str | None = None


class AuthorUpdate(AuthorIn):
    pass


class Author(BaseModel):
    author_id: int
    first_name: str | None
    last_name: str | None
    name: str
    birth_year: int | None
    death_year: int | None
    nationality: str | None
    book_count: int


class BookBrief(BaseModel):
    book_id: int
    title: str
    publication_year: int | None
    small_image_url: str | None


class AuthorDetail(Author):
    books: list[BookBrief]


# --- Books and copies ----------------------------------------------------------

class Copy(BaseModel):
    copy_id: int
    book_id: int
    barcode: str
    acquisition_date: date | None
    condition: str | None
    shelf_location: str | None
    replacement_cost: float | None
    copy_status: CopyStatus


class CopyWithBook(Copy):
    title: str
    current_loan_id: int | None = Field(description="The open loan, if the copy is out")
    held_for_reservation_id: int | None = Field(description="The reservation it is set aside for, if Reserved")


class CopyIn(Strict):
    barcode: str | None = Field(default=None, min_length=1, description="Leave out to get one made for you (LIB + number)")
    acquisition_date: date | None = None
    condition: str | None = None
    shelf_location: str | None = None
    replacement_cost: float | None = Field(default=None, ge=0)


class CopyUpdate(Strict):
    barcode: str | None = Field(default=None, min_length=1)
    acquisition_date: date | None = None
    condition: str | None = None
    shelf_location: str | None = None
    replacement_cost: float | None = Field(default=None, ge=0)
    copy_status: Literal["Available", "Lost", "Damaged", "In Repair"] | None = Field(
        default=None,
        description="On Loan and Reserved are set by checkouts and reservations, never by hand",
    )


class BookSummary(BaseModel):
    book_id: int
    title: str
    isbn: str | None
    isbn13: str | None
    publication_year: int | None
    language: str | None
    average_rating: float | None
    ratings_count: int | None
    image_url: str | None
    small_image_url: str | None
    authors: list[AuthorRef]
    category: CategoryRef | None
    publisher: PublisherRef | None
    copies_total: int
    copies_available: int


class BookDetail(BookSummary):
    edition: str | None
    page_count: int | None
    date_added: date
    goodreads_book_id: int | None
    copies: list[Copy]
    waiting_reservations: int = Field(description="Members in the queue for this title")


class BookIn(Strict):
    title: str = Field(min_length=1)
    isbn: str | None = Field(default=None, description="ISBN-10; checked with its check digit")
    isbn13: str | None = Field(default=None, description="ISBN-13; checked with its check digit")
    publication_year: int | None = Field(default=None, gt=0)
    publisher_id: int | None = None
    category_id: int | None = None
    edition: str | None = None
    language: str | None = None
    page_count: int | None = Field(default=None, gt=0)
    image_url: str | None = None
    small_image_url: str | None = None
    author_ids: list[int] = Field(default_factory=list, description="In cover order")


class BookUpdate(Strict):
    title: str | None = Field(default=None, min_length=1)
    isbn: str | None = None
    isbn13: str | None = None
    publication_year: int | None = Field(default=None, gt=0)
    publisher_id: int | None = None
    category_id: int | None = None
    edition: str | None = None
    language: str | None = None
    page_count: int | None = Field(default=None, gt=0)
    image_url: str | None = None
    small_image_url: str | None = None
    author_ids: list[int] | None = Field(default=None, description="Replaces the whole author list")


# --- People --------------------------------------------------------------------

class StaffIn(Strict):
    first_name: str = Field(min_length=1)
    last_name: str = Field(min_length=1)
    email: EmailStr | None = None
    job_title: str | None = None
    hire_date: date | None = None
    staff_status: StaffStatus = "Active"
    is_supervisor: bool = Field(default=False, description="Supervisors may override (change or waive) fees")


class StaffUpdate(Strict):
    first_name: str | None = Field(default=None, min_length=1)
    last_name: str | None = Field(default=None, min_length=1)
    email: EmailStr | None = None
    job_title: str | None = None
    hire_date: date | None = None
    staff_status: StaffStatus | None = None
    is_supervisor: bool | None = None


class Staff(BaseModel):
    staff_id: int
    first_name: str
    last_name: str
    email: str | None
    job_title: str | None
    hire_date: date | None
    staff_status: StaffStatus
    is_supervisor: bool


class MemberIn(Strict):
    first_name: str = Field(min_length=1)
    last_name: str = Field(min_length=1)
    email: EmailStr | None = None
    phone: str | None = None
    street_address: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    membership_type: MembershipType | None = Field(
        default=None, description="If given, a one-year membership starting today is created too"
    )


class MemberUpdate(Strict):
    first_name: str | None = Field(default=None, min_length=1)
    last_name: str | None = Field(default=None, min_length=1)
    email: EmailStr | None = None
    phone: str | None = None
    street_address: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    member_status: MemberStatus | None = None


class Member(BaseModel):
    member_id: int
    first_name: str
    last_name: str
    email: str | None
    phone: str | None
    street_address: str | None
    city: str | None
    state: str | None
    postal_code: str | None
    date_registered: date
    member_status: MemberStatus


class Membership(BaseModel):
    membership_id: int
    member_id: int
    membership_type: MembershipType
    start_date: date
    expiration_date: date | None
    membership_status: MembershipStatus


class MembershipIn(Strict):
    """Membership is free (a public library): there is no fee."""
    membership_type: MembershipType
    start_date: date | None = Field(default=None, description="Defaults to today")
    expiration_date: date | None = Field(default=None, description="Defaults to one year after the start, minus a day")


class MembershipUpdate(Strict):
    expiration_date: date | None = None
    membership_status: MembershipStatus | None = None


class MemberDetail(Member):
    current_membership: Membership | None = Field(description="The membership covering today, if any")
    can_borrow: bool = Field(description="Whether a checkout would be allowed right now")
    borrow_blockers: list[str] = Field(description="Why the member can't check out now; empty when they can")
    checkout_rule: CheckoutRule = Field(
        description="From the fee balance: under $20 'no limit', $20-$25 'one book at a time', over $25 'blocked'")
    open_loans: int
    overdue_loans: int
    long_overdue_loans: int = Field(description="Books out 90 or more days overdue (each blocks checkout)")
    balance_due: float = Field(description="Fee balance: unpaid fines (not waived ones) plus unpaid book purchases")
    open_reservations: int


# --- Circulation ---------------------------------------------------------------

class Loan(BaseModel):
    loan_id: int
    copy_id: int
    barcode: str
    book_id: int
    title: str
    small_image_url: str | None
    member_id: int
    member_name: str
    checkout_date: date
    due_date: date
    return_date: date | None
    renewal_count: int
    loan_status: LoanStatus = Field(description="'Overdue' is worked out from today's date")
    days_overdue: int = Field(description="0 unless the loan is still out and past due")
    checked_out_by: int | None
    returned_to: int | None


class Fine(BaseModel):
    fine_id: int
    loan_id: int
    member_id: int
    member_name: str
    book_id: int
    title: str
    fine_type: FineType
    fine_date: date = Field(description="For an Overdue fine: the first day the book was late")
    amount_assessed: float = Field(description="An Overdue fine for a book still out grows every day")
    amount_paid: float
    outstanding: float = Field(description="What is still owed; 0 when waived")
    payment_status: PaymentStatus
    payment_date: date | None
    overridden: bool = Field(description="A supervisor changed or waived it, or it was wiped by a purchase "
                                         "(see GET /fee-overrides); it no longer grows")


class OverrideIn(Strict):
    staff_id: int = Field(description="The supervisor making the change (staff with is_supervisor true)")
    new_amount: float = Field(ge=0, description="The new amount (a fine) or price (a purchase)")
    reason: str = Field(min_length=1, description="Why: required, written for the record")


class WaiveIn(Strict):
    staff_id: int = Field(description="The supervisor waiving the fine")
    reason: str = Field(min_length=1, description="Why: required, written for the record")


FeeOverrideAction = Literal["Changed amount", "Waived", "Wiped: book purchased"]


class FeeOverride(BaseModel):
    override_id: int
    fine_id: int | None
    purchase_id: int | None
    member_id: int | None
    staff_id: int | None = Field(description="The supervisor; null when the system did it (a purchase wiping fines)")
    staff_name: str | None
    override_date: date
    action: FeeOverrideAction
    old_amount: float
    new_amount: float
    reason: str


class Reservation(BaseModel):
    reservation_id: int
    member_id: int
    member_name: str
    book_id: int
    title: str
    small_image_url: str | None
    reservation_date: date
    expiration_date: date | None
    reservation_status: ReservationStatus
    notification_date: date | None
    held_copy_id: int | None
    held_copy_barcode: str | None
    queue_position: int | None = Field(description="1 = next in line; only for Waiting reservations")


class LoanDetail(Loan):
    fines: list[Fine]


class CheckoutIn(Strict):
    member_id: int
    copy_id: int | None = Field(default=None, description="Send copy_id or barcode")
    barcode: str | None = None
    staff_id: int | None = Field(default=None, description="Who is at the desk; leave out for self-service")


class ReturnIn(Strict):
    staff_id: int | None = None
    return_date: date | None = Field(default=None, description="Defaults to today")


class StaffAction(Strict):
    staff_id: int | None = None


class ReturnResult(BaseModel):
    loan: Loan
    fine: Fine | None = Field(description="The overdue fine charged, if the book was late")
    hold: Reservation | None = Field(description="If someone was waiting, the copy is now held for them")


class LostResult(BaseModel):
    loan: Loan
    fine: Fine | None


class Purchase(BaseModel):
    purchase_id: int
    loan_id: int
    member_id: int
    member_name: str
    copy_id: int
    barcode: str
    book_id: int
    title: str
    purchase_date: date
    price: float = Field(description="The copy's replacement cost")
    amount_paid: float
    outstanding: float
    payment_status: PurchaseStatus
    payment_date: date | None
    sold_by: int | None
    overridden: bool = Field(description="A supervisor has changed this price (see GET /fee-overrides)")


class PurchaseIn(Strict):
    staff_id: int | None = None
    pay_now: float | None = Field(default=None, gt=0, description="Optional payment taken at the same time")


class PurchaseResult(BaseModel):
    loan: Loan
    purchase: Purchase


class FineIn(Strict):
    loan_id: int
    fine_type: FineType
    amount_assessed: float = Field(gt=0)
    fine_date: date | None = Field(default=None, description="Defaults to today")


class PaymentIn(Strict):
    amount: float = Field(gt=0)
    payment_date: date | None = Field(default=None, description="Defaults to today")


class ReservationIn(Strict):
    member_id: int
    book_id: int


class ExpireResult(BaseModel):
    expired: int
    reservations: list[Reservation]


# --- Overview ------------------------------------------------------------------

class Rules(BaseModel):
    loan_days: int
    max_renewals: int
    fee_one_book_at: float = Field(description="Fee balance from which a member may have only one book out (20.0)")
    fee_block_over: float = Field(description="Fee balance above which checkout is blocked (25.0)")
    long_overdue_days: int = Field(description="Days overdue at which a book blocks checkout until returned or bought (90)")
    fine_per_day: float
    fine_cap: float
    hold_pickup_days: int
    fines_update: str = Field(description="When overdue fines are recalculated")
    today: date


class Stats(BaseModel):
    books: int
    authors: int
    copies: int
    copies_by_status: dict[str, int]
    members: int
    members_by_status: dict[str, int]
    open_loans: int
    overdue_loans: int
    long_overdue_loans: int
    unpaid_fines_total: float
    unpaid_purchases_total: float
    waiting_reservations: int
    ready_for_pickup: int
