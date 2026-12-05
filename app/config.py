"""Settings for the library API.

Values that change between computers (where the database is, the time zone)
come from environment variables, which docker-compose.yml sets. The library
rules below are the numbers from the Week 2 assignment's sample_data.py.
"""
import os
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Where PostgreSQL is. Inside Docker the API reaches it at host "db"; from
# your own computer (tests, psql) it is localhost port 5433.
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://library:library@localhost:5433/library")

# "Today" for due dates and overdue checks is the date in this time zone, so
# a book returned in the evening isn't counted as returned tomorrow (the
# Week 2 UTC bug).
TIMEZONE = os.environ.get("LIBRARY_TIMEZONE", "America/Denver")

# Load books.csv and the sample people/loans when the database is empty.
AUTO_SEED = os.environ.get("AUTO_SEED", "true").lower() in ("1", "true", "yes")
BOOKS_CSV = Path(os.environ.get("BOOKS_CSV", ROOT / "data" / "books.csv"))

# --- Library rules (Week 2 numbers) ------------------------------------------
LOAN_DAYS = 21                    # a checkout is due 21 days later; a renewal adds 21 more
MAX_RENEWALS = 2                  # renewals allowed per loan

# --- Checkout limits by fee balance (Abigail's rules, 2026-12-05) -----------
# A member's fee balance = unpaid fines + unpaid book purchases.
#   under $20          -> as many books as they like
#   $20 up to $25      -> one book at a time (return it before borrowing another)
#   over $25           -> no checkout until paid down to $25 or less
FEE_ONE_BOOK_AT = Decimal("20.00")
FEE_BLOCK_OVER = Decimal("25.00")
# A book this many days overdue blocks checkout until it is returned and its
# fines are paid, or it is bought at its replacement cost.
LONG_OVERDUE_DAYS = 90
FINE_PER_DAY = Decimal("0.25")    # overdue fine per day late
FINE_CAP = Decimal("10.00")       # an overdue fine never goes above this
HOLD_PICKUP_DAYS = 7              # days a member has to collect a held copy

# Default yearly fee by membership type (used when a new membership doesn't say).
MEMBERSHIP_FEES = {
    "Adult": Decimal("25.00"),
    "Senior": Decimal("10.00"),
    "Student": Decimal("10.00"),
    "Child": Decimal("0.00"),
    "Family": Decimal("40.00"),
    "Free Community Membership": Decimal("0.00"),
}
