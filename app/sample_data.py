"""Make the fake library data: data/sample/*.csv.

The backend loads these files (see seed.py); this script is only for the
backend owner, to make them again from scratch:

    python -m app.sample_data                 # as of today, seed 2026
    python -m app.sample_data --seed 7        # different made-up people and loans

It invents, the same way week 2's sample_data.py and link_books.py did:
10 categories and 10 publishers (each book gets one; books.csv has neither,
so they are NOT real facts), 6 staff, 300 members with membership history,
1-3 copies of every book, about 18 months of loans for the 2,000 most popular
titles, fines and reservations. People, emails (@example.com) and phone
numbers (555-01xx) are invented.

The same seed and date always give exactly the same files.
"""
import argparse
import csv
import json
import random
import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from app import clock, config
from app.catalog import read_catalog

SAMPLE_DIR = config.ROOT / "data" / "sample"

# --- Week 2 reference data ---------------------------------------------------

CATEGORIES = [
    ("Fiction", "Imaginative narrative prose"),
    ("Fantasy", "Fiction featuring magic or supernatural worlds"),
    ("Science Fiction", "Fiction based on imagined science or technology"),
    ("Mystery", "Crime, detective, and suspense stories"),
    ("Biography", "Accounts of real people's lives"),
    ("History", "Accounts and analysis of past events"),
    ("Nonfiction", "Factual works not covered by a more specific category"),
    ("Romance", "Stories centered on romantic relationships"),
    ("Children's Literature", "Books written for young readers"),
    ("Technology", "Computing, engineering, and applied science"),
]

# Week 2 link_books.py: first category with a matching keyword wins (whole words, any case).
CATEGORY_KEYWORDS = [
    ("Children's Literature", ['disney', 'ramona', 'dr. seuss', 'magic tree house', 'junie b',
                               'berenstain', 'beverly cleary', 'roald dahl', 'eric carle', 'curious george',
                               'diary of a wimpy kid', 'mo willems', 'shel silverstein', 'little golden']),
    ('Science Fiction', ['star wars', 'star trek', 'dune', 'robot', 'galaxy', 'mars', 'alien', 'android',
                         'dystopia', 'divergent', 'hunger games', 'philip k. dick', 'isaac asimov',
                         'orson scott card', 'arthur c. clarke', 'ray bradbury']),
    ('Fantasy', ['harry potter', 'dragon', 'magic', 'witch', 'wizard', 'throne', 'sword', 'fae', 'faerie',
                 'vampire', 'vampires', 'sorcerer', 'shadowhunter', 'tolkien', 'percy jackson', 'narnia', 'kingdom',
                 'brandon sanderson', 'terry pratchett', 'neil gaiman']),
    ('Mystery', ['murder', 'mystery', 'detective', 'kill', 'dead', 'death', 'crime', 'alex cross', 'plum',
                 'agatha christie', 'james patterson', 'j.d. robb', 'michael connelly', 'lee child',
                 'harlan coben', 'sherlock', 'thriller', 'gone girl']),
    ('Romance', ['love', 'kiss', 'bride', 'rapture', 'heart', 'wedding', 'nora roberts', 'nicholas sparks',
                 'jude deveraux', 'julia quinn', 'colleen hoover', 'sylvia day', 'e.l. james']),
    ('Biography', ['memoir', 'autobiography', 'biography', 'life of', 'a true story', 'diary of',
                   'my life', 'letters']),
    ('History', ['history', 'war', 'civil', 'empire', 'revolution', 'holocaust', 'ancient', 'century']),
    ('Technology', ['relativity', 'science', 'computer', 'code', 'data', 'physics', 'universe',
                    'engineer', 'internet', 'technology', 'brain']),
    ('Nonfiction', ['how to', 'guide', 'habits', 'power of', 'lessons', 'essays', 'mind',
                    'success', 'money', 'leadership', 'bible', 'god']),
]
CATEGORY_PATTERNS = [
    (name, re.compile(r'\b(?:' + '|'.join(re.escape(w) for w in words) + r')\b', re.IGNORECASE))
    for name, words in CATEGORY_KEYWORDS
]
FALLBACK_WEIGHTS = {'Fiction': 10, 'Fantasy': 2, 'Mystery': 2, 'Romance': 2, 'Science Fiction': 1,
                    "Children's Literature": 1, 'Nonfiction': 1, 'Biography': 1, 'History': 1}

PUBLISHERS = [
    ('Penguin Random House', 'New York', 'NY', 'United States', 'https://www.penguinrandomhouse.com'),
    ('HarperCollins Publishers', 'New York', 'NY', 'United States', 'https://www.harpercollins.com'),
    ('Simon & Schuster', 'New York', 'NY', 'United States', 'https://www.simonandschuster.com'),
    ('Macmillan Publishers', 'New York', 'NY', 'United States', 'https://us.macmillan.com'),
    ('Hachette Book Group', 'New York', 'NY', 'United States', 'https://www.hachettebookgroup.com'),
    ('Scholastic', 'New York', 'NY', 'United States', 'https://www.scholastic.com'),
    ('Little, Brown and Company', 'New York', 'NY', 'United States', 'https://www.littlebrown.com'),
    ('W. W. Norton & Company', 'New York', 'NY', 'United States', 'https://wwnorton.com'),
    ('Bloomsbury Publishing', 'London', None, 'United Kingdom', 'https://www.bloomsbury.com'),
    ('Oxford University Press', 'Oxford', None, 'United Kingdom', 'https://global.oup.com'),
]

# (first, last, job title, hired this many days ago, status)
STAFF = [
    ('Margaret', 'Okafor', 'Library Director', 4200, 'Active'),
    ('Daniel', 'Reyes', 'Circulation Supervisor', 2600, 'Active'),
    ('Priya', 'Natarajan', 'Circulation Clerk', 900, 'Active'),
    ('Tom', 'Becker', 'Circulation Clerk', 400, 'Active'),
    ('Lucy', 'Hammond', "Children's Librarian", 1800, 'Active'),
    ('Victor', 'Salas', 'Reference Librarian', 3000, 'Inactive'),  # left about a year ago
]
STAFF_LEFT_DAYS_AGO = 365
# Staff with these titles are supervisors: they may override fees (with a reason).
SUPERVISOR_TITLES = {"Library Director", "Circulation Supervisor"}

FIRST_NAMES = ['Olivia', 'Liam', 'Emma', 'Noah', 'Ava', 'Elijah', 'Sophia', 'James', 'Isabella',
               'Lucas', 'Mia', 'Mateo', 'Amelia', 'Ethan', 'Harper', 'Aiden', 'Evelyn', 'Jackson',
               'Aaliyah', 'Wei', 'Fatima', 'Diego', 'Hana', 'Kwame', 'Grace', 'Omar', 'Chloe',
               'Ravi', 'Nora', 'Samuel', 'Zoe', 'Malik', 'Lily', 'Jonah', 'Camila', 'Ines',
               'Arthur', 'Dorothy', 'Harold', 'Beatrice']
LAST_NAMES = ['Smith', 'Johnson', 'Garcia', 'Nguyen', 'Patel', 'Kim', 'Brown', 'Martinez', 'Lopez',
              'Wilson', 'Anderson', 'Thomas', 'Taylor', 'Moore', 'Jackson', 'Lee', 'Harris', 'Clark',
              'Lewis', 'Walker', 'Young', 'Allen', 'Wright', 'Scott', 'Torres', 'Hill', 'Adams',
              'Baker', 'Nelson', 'Carter', 'Mitchell', 'Roberts', 'Chen', 'Okonkwo', 'Haddad']
STREETS = ['Maple Ave', 'Oak St', 'Cedar Ln', 'Elm St', 'Pine Rd', 'Birch Way', 'Willow Dr',
           'Lake Shore Blvd', 'Hillcrest Rd', 'Main St', 'Park Pl', 'River Rd']
CITIES = [('Springfield', 'OH', '45501'), ('Fairview', 'OH', '44126'), ('Riverside', 'OH', '45431'),
          ('Greenville', 'OH', '45331')]
MEMBERSHIP_WEIGHTS = {'Adult': 10, 'Senior': 4, 'Student': 4, 'Child': 3, 'Family': 3, 'Free Community Membership': 2}
# Week 2 mix of member statuses (30 : 4 : 3 : 3).
MEMBER_STATUS_WEIGHTS = {'Active': 30, 'Expired': 4, 'Inactive': 3, 'Suspended': 3}
CONDITIONS = ['New', 'Good', 'Good', 'Good', 'Fair', 'Fair', 'Worn']

# The old rule the sample loans were made under (at most 5 books out each).
# The live rules are in config.py; this stays 5 so the sample data never changes.
SAMPLE_MAX_OPEN_LOANS = 5

# Scale (week 2 had 300 books and 40 members; this covers all 10,000 books).
MEMBER_COUNT = 300
CIRCULATING_TITLES = 2000      # loan history only for the most popular titles
HISTORY_DAYS = 540             # about 18 months of loans

# --- The files -----------------------------------------------------------------
# One CSV per table, in loading order. The database columns come first; the
# columns after them (titles, names) are only there so a person can read the
# file, and the loader ignores them.

COLUMNS = {
    "categories": ["category_id", "category_name", "description"],
    "publishers": ["publisher_id", "publisher_name", "city", "state", "country", "website"],
    "book_details": ["book_id", "category_id", "publisher_id", "date_added"],
    "staff": ["staff_id", "first_name", "last_name", "email", "job_title", "hire_date", "staff_status",
              "is_supervisor"],
    "members": ["member_id", "first_name", "last_name", "email", "phone", "street_address", "city", "state",
                "postal_code", "date_registered", "member_status"],
    "memberships": ["membership_id", "member_id", "membership_type", "start_date", "expiration_date",
                    "membership_status"],
    "book_copies": ["copy_id", "book_id", "barcode", "acquisition_date", "condition", "shelf_location",
                    "replacement_cost", "copy_status"],
    "loans": ["loan_id", "copy_id", "member_id", "checkout_date", "due_date", "return_date", "renewal_count",
              "loan_status", "checked_out_by", "returned_to"],
    "fines": ["fine_id", "loan_id", "fine_type", "fine_date", "amount_assessed", "amount_paid", "payment_status",
              "payment_date"],
    "reservations": ["reservation_id", "member_id", "book_id", "reservation_date", "expiration_date",
                     "reservation_status", "notification_date", "held_copy_id"],
    "purchases": ["purchase_id", "loan_id", "member_id", "copy_id", "purchase_date", "price", "amount_paid",
                  "payment_status", "payment_date", "sold_by"],
    "fee_overrides": ["override_id", "fine_id", "purchase_id", "staff_id", "override_date", "action",
                      "old_amount", "new_amount", "reason"],
}
READABLE = {
    "book_details": ["title", "category_name", "publisher_name"],
    "memberships": ["member_name"],
    "book_copies": ["title"],
    "loans": ["barcode", "title", "member_name"],
    "fines": ["member_name", "title"],
    "reservations": ["member_name", "title"],
    "purchases": ["member_name", "title"],
}
DATE_COLUMNS = {"date_added", "hire_date", "date_registered", "start_date", "expiration_date", "payment_date",
                "acquisition_date", "checkout_date", "due_date", "return_date", "fine_date", "reservation_date",
                "notification_date", "purchase_date", "override_date"}

# Made-up retail prices, shaped like real US book prices (2026-12-05).
# Each book gets one price, and every copy of it costs that to replace or buy.
PRICE_FORMATS = [   # (format, weight, prices to pick from)
    ("mass-market paperback", 30, [Decimal("7.99"), Decimal("8.99"), Decimal("9.99")]),
    ("trade paperback", 45, [Decimal(f"{d}.99") for d in range(12, 19)]),
    ("hardcover", 25, [Decimal(f"{d}.99") for d in range(22, 30)]),
]
CHILDRENS_PRICES = [Decimal(f"{d}.99") for d in range(6, 13)]
# Members the frontend guide uses as examples: past purchases never go to them,
# so their balances and checkout rules stay as the guide describes.
GUIDE_MEMBERS = {27, 32, 35, 43, 52, 58, 78, 90, 95, 114, 147, 161, 164, 177, 233, 245, 250, 259}
ABOUT_FILE = "generated.json"


def add_year(d: date) -> date:
    try:
        return d.replace(year=d.year + 1)
    except ValueError:  # 29 February
        return d.replace(year=d.year + 1, day=28)


def pick_category(text: str, rng: random.Random) -> str:
    for name, pattern in CATEGORY_PATTERNS:
        if pattern.search(text):
            return name
    return rng.choices(list(FALLBACK_WEIGHTS), list(FALLBACK_WEIGHTS.values()))[0]


# --- The generator ----------------------------------------------------------

class Generator:
    def __init__(self, seed: int, today: date, catalog: dict):
        self.rng = random.Random(seed)
        self.today = today
        self.catalog = catalog
        self.history_start = today - timedelta(days=HISTORY_DAYS)
        self.rows: dict[str, list[dict]] = {t: [] for t in COLUMNS}
        self.next_id: dict[str, int] = {}

    def add(self, table: str, id_col: str, **cols) -> int:
        new_id = self.next_id.get(table, 1)
        self.next_id[table] = new_id + 1
        self.rows[table].append({id_col: new_id, **cols})
        return new_id

    def rand_date(self, start: date, end: date) -> date:
        return start + timedelta(days=self.rng.randint(0, max(0, (end - start).days)))

    def run(self) -> "Generator":
        self.reference_data()
        self.book_details()
        self.staff()
        self.members()
        self.copies()
        self.loans()
        self.fines()
        self.reservations()
        self.long_overdue_examples()
        self.book_prices()
        self.past_purchases()
        return self

    # -- catalog ---------------------------------------------------------------

    def reference_data(self):
        self.category_ids = {name: self.add("categories", "category_id", category_name=name, description=desc)
                             for name, desc in CATEGORIES}
        self.publisher_ids = [self.add("publishers", "publisher_id", publisher_name=n, city=c, state=s,
                                       country=co, website=w) for n, c, s, co, w in PUBLISHERS]

    def book_details(self):
        """The made-up part of each book: its publisher, category and the day the library added it."""
        self.book_ids = []
        for book in self.catalog["books"]:
            # Guess from the title and authors exactly as written in books.csv.
            text = self.catalog["raw_text"][book["book_id"]]
            self.rows["book_details"].append({
                "book_id": book["book_id"],
                "category_id": self.category_ids[pick_category(text, self.rng)],
                "publisher_id": self.rng.choice(self.publisher_ids),
                "date_added": self.rand_date(self.today - timedelta(days=6 * 365), self.today - timedelta(days=400)),
            })
            self.book_ids.append(book["book_id"])

    # -- people ----------------------------------------------------------------

    def staff(self):
        self.staff_rows = []   # (staff_id, hired, left)
        for first, last, title, hired_ago, status in STAFF:
            hired = self.today - timedelta(days=hired_ago)
            sid = self.add("staff", "staff_id", first_name=first, last_name=last,
                           email=f"{first[0].lower()}{last.lower()}@library.example.com",
                           job_title=title, hire_date=hired, staff_status=status,
                           is_supervisor=title in SUPERVISOR_TITLES)
            left = self.today - timedelta(days=STAFF_LEFT_DAYS_AGO) if status == "Inactive" else None
            self.staff_rows.append((sid, hired, left))

    def staff_on(self, d: date) -> int | None:
        """A staff member working on date d, or None (self-service) about 1 time in 8."""
        if self.rng.random() < 0.125:
            return None
        working = [sid for sid, hired, left in self.staff_rows if hired <= d and (left is None or d < left)]
        return self.rng.choice(working) if working else None

    def members(self):
        types, type_weights = list(MEMBERSHIP_WEIGHTS), list(MEMBERSHIP_WEIGHTS.values())
        used = set()
        self.member_rows = {}
        for _ in range(MEMBER_COUNT):
            status = self.rng.choices(list(MEMBER_STATUS_WEIGHTS), list(MEMBER_STATUS_WEIGHTS.values()))[0]
            while True:
                first, last = self.rng.choice(FIRST_NAMES), self.rng.choice(LAST_NAMES)
                if (first, last) not in used:
                    used.add((first, last))
                    break
            city, state, postal = self.rng.choice(CITIES)
            registered = self.rand_date(self.today - timedelta(days=4 * 365), self.today - timedelta(days=45))
            mtype = self.rng.choices(types, type_weights)[0]
            mid = self.add("members", "member_id", first_name=first, last_name=last,
                           email=f"{first.lower()}.{last.lower()}@example.com" if self.rng.random() < 0.9 else None,
                           phone=f"555-01{self.rng.randint(0, 99):02d}",
                           street_address=f"{self.rng.randint(10, 9999)} {self.rng.choice(STREETS)}",
                           city=city, state=state, postal_code=postal,
                           date_registered=registered, member_status=status)
            self.member_rows[mid] = {"registered": registered, "status": status,
                                     "periods": self.memberships(mid, registered, status, mtype)}

    def memberships(self, mid, registered, member_status, mtype):
        """Back-to-back yearly periods from registration (week 2 rules). Free: a public library."""
        periods, start = [], registered
        while True:
            end = add_year(start) - timedelta(days=1)
            if end >= self.today:
                break
            periods.append([start, end, "Expired"])
            start = end + timedelta(days=1)
        if member_status in ("Active", "Suspended"):
            periods.append([start, end, member_status])   # renewed through today
        else:
            if periods:
                periods = periods[:self.rng.randint(1, len(periods))]
            else:
                periods = [[start, self.rand_date(start, self.today - timedelta(days=1)), "Expired"]]
            if member_status == "Inactive":
                periods[-1][2] = "Cancelled"
        for start, end, status in periods:
            self.add("memberships", "membership_id", member_id=mid, membership_type=mtype, start_date=start,
                     expiration_date=end, membership_status=status)
        return periods

    def members_who_could_borrow(self, d: date) -> list[int]:
        ok = []
        for mid, m in self.member_rows.items():
            for start, end, status in m["periods"]:
                if start <= d <= end and status in ("Active", "Expired"):
                    ok.append(mid)
                    break
        return ok

    # -- copies and circulation ------------------------------------------------

    def copies(self):
        self.copy_rows = []   # (copy_id, book_id, acquired, cost)
        for book_id in self.book_ids:
            for _ in range(self.rng.choices([1, 2, 3], [5, 3, 2])[0]):
                acquired = self.rand_date(self.today - timedelta(days=6 * 365), self.today - timedelta(days=60))
                cost = Decimal(str(round(self.rng.uniform(8, 35), 2))).quantize(Decimal("0.01"))
                cid = self.add("book_copies", "copy_id", book_id=book_id, barcode="",
                               acquisition_date=acquired, condition=self.rng.choice(CONDITIONS),
                               shelf_location=f"{self.rng.choice('ABCDEFGH')}-{self.rng.randint(1, 30):02d}",
                               replacement_cost=cost, copy_status="Available")
                self.rows["book_copies"][-1]["barcode"] = f"LIB{100000 + cid}"
                self.copy_rows.append((cid, book_id, acquired, cost))

    def set_copy_status(self, copy_id: int, status: str, condition: str | None = None):
        row = self.rows["book_copies"][copy_id - 1]
        row["copy_status"] = status
        if condition:
            row["condition"] = condition

    def loans(self):
        """Walk each circulating copy forward through time, lending it out with gaps in between.
        A loan that would come back after today is left open (still checked out)."""
        circulating = set(self.book_ids[:CIRCULATING_TITLES])
        self.returned_loans, self.open_loans = [], []
        open_count: dict[int, int] = {}
        # Only members who can borrow TODAY may still have a book out.
        can_borrow_today = {m for m in self.members_who_could_borrow(self.today)
                            if self.member_rows[m]["status"] == "Active"}
        for cid, book_id, acquired, cost in self.copy_rows:
            if book_id not in circulating or self.rng.random() < 0.4:
                continue
            t = max(acquired, self.history_start) + timedelta(days=self.rng.randint(0, 150))
            while t <= self.today:
                borrowers = self.members_who_could_borrow(t)
                if not borrowers:
                    t += timedelta(days=30)
                    continue
                renewals = self.rng.choices([0, 1, 2], [7, 2, 1])[0]
                due = t + timedelta(days=config.LOAN_DAYS * (1 + renewals))
                if self.rng.random() < 0.75:
                    back = t + timedelta(days=self.rng.randint(3, (due - t).days))
                else:
                    back = due + timedelta(days=self.rng.randint(1, 45))
                returned = back if back <= self.today else None
                if returned is None:
                    # At most MAX_OPEN_LOANS books out per member.
                    borrowers = [m for m in borrowers if m in can_borrow_today
                                 and open_count.get(m, 0) < SAMPLE_MAX_OPEN_LOANS]
                    if not borrowers:
                        break
                mid = self.rng.choice(borrowers)
                lid = self.add("loans", "loan_id", copy_id=cid, member_id=mid, checkout_date=t, due_date=due,
                               return_date=returned, renewal_count=renewals,
                               loan_status="Returned" if returned else "Checked Out",
                               checked_out_by=self.staff_on(t),
                               returned_to=self.staff_on(returned) if returned else None)
                loan = (lid, cid, book_id, mid, t, due, returned, cost)
                if returned is None:
                    self.open_loans.append(loan)
                    open_count[mid] = open_count.get(mid, 0) + 1
                    self.set_copy_status(cid, "On Loan")
                    break
                self.returned_loans.append(loan)
                t = returned + timedelta(days=self.rng.randint(10, 200))

    def fines(self):
        # Overdue fines for loans that came back late (same formula as the API).
        for lid, cid, book_id, mid, out, due, returned, cost in self.returned_loans:
            days_late = (returned - due).days
            if days_late > 0:
                self.fine(lid, "Overdue", returned, min(config.FINE_CAP, config.FINE_PER_DAY * days_late))

        # A few long-overdue open loans are declared lost: copy Lost, member charged its replacement cost.
        overdue = [l for l in self.open_loans if (self.today - l[5]).days > 21]
        for loan in self.rng.sample(overdue, min(8, len(overdue))):
            lid, cid, book_id, mid, out, due, returned, cost = loan
            self.rows["loans"][lid - 1]["loan_status"] = "Lost"
            self.set_copy_status(cid, "Lost")
            self.fine(lid, "Lost Book", due + timedelta(days=21), cost)
            self.open_loans.remove(loan)

        # Some copies came back damaged: charge the last borrower, take the copy off the shelf.
        busy = {l[1] for l in self.open_loans} | {
            r["copy_id"] for r in self.rows["book_copies"] if r["copy_status"] != "Available"}
        last_loan = {}
        for loan in self.returned_loans:
            if loan[1] not in busy:
                last_loan[loan[1]] = loan
        for i, (lid, cid, book_id, mid, out, due, returned, cost) in enumerate(
                self.rng.sample(sorted(last_loan.values()), min(10, len(last_loan)))):
            self.set_copy_status(cid, "Damaged" if i < 5 else "In Repair", "Damaged")
            self.fine(lid, "Damaged Book", returned, (cost * Decimal("0.5")).quantize(Decimal("0.01")))

        # One-off charges, e.g. a lost barcode label.
        for loan in self.rng.sample(self.returned_loans, min(3, len(self.returned_loans))):
            self.fine(loan[0], "Other", loan[6], Decimal("2.00"))

    def fine(self, lid: int, ftype: str, fine_date: date, amount: Decimal):
        amount = Decimal(amount).quantize(Decimal("0.01"))
        r = self.rng.random()
        if r < 0.55:
            status, paid = "Paid", amount
        elif r < 0.70 and amount >= 1:
            status, paid = "Partially Paid", (amount * Decimal(str(round(self.rng.uniform(0.2, 0.8), 2)))).quantize(Decimal("0.01"))
        elif r < 0.88:
            status, paid = "Unpaid", Decimal("0.00")
        else:
            status, paid = "Waived", Decimal("0.00")
        if status == "Partially Paid" and not (0 < paid < amount):
            status, paid = "Unpaid", Decimal("0.00")
        paid_on = min(self.today, fine_date + timedelta(days=self.rng.randint(0, 21))) if status == "Paid" else None
        self.add("fines", "fine_id", loan_id=lid, fine_type=ftype, fine_date=fine_date, amount_assessed=amount,
                 amount_paid=paid, payment_status=status, payment_date=paid_on)

    def reservations(self):
        can_borrow_now = [m for m in self.members_who_could_borrow(self.today)
                          if self.member_rows[m]["status"] == "Active"]
        open_pairs = set()
        on_loan_to = {(l[3], l[2]) for l in self.open_loans}   # (member, book) pairs already out

        def open_reservation(book_id, status, placed, notified=None, expires=None, held=None):
            for _ in range(20):
                mid = self.rng.choice(can_borrow_now)
                if (mid, book_id) not in open_pairs and (mid, book_id) not in on_loan_to:
                    open_pairs.add((mid, book_id))
                    return self.add("reservations", "reservation_id", member_id=mid, book_id=book_id,
                                    reservation_date=placed, expiration_date=expires,
                                    reservation_status=status, notification_date=notified, held_copy_id=held)

        # Waiting: titles with every copy currently out. Some have a queue of 2-3.
        statuses: dict[int, set] = {}
        for c in self.rows["book_copies"]:
            statuses.setdefault(c["book_id"], set()).add(c["copy_status"])
        all_out = [b for b, s in statuses.items() if s == {"On Loan"}]
        for book_id in self.rng.sample(all_out, min(25, len(all_out))):
            for _ in range(self.rng.choices([1, 2, 3], [6, 3, 1])[0]):
                open_reservation(book_id, "Waiting", self.today - timedelta(days=self.rng.randint(0, 20)))

        # Ready for Pickup: an available copy is set aside and the member has been notified.
        circulating = set(self.book_ids[:CIRCULATING_TITLES])
        available = [(c["copy_id"], c["book_id"]) for c in self.rows["book_copies"]
                     if c["copy_status"] == "Available" and c["book_id"] in circulating]
        for cid, book_id in self.rng.sample(available, min(10, len(available))):
            placed = self.today - timedelta(days=self.rng.randint(3, 15))
            notified = self.today - timedelta(days=self.rng.randint(0, 2))
            if open_reservation(book_id, "Ready for Pickup", placed, notified,
                                notified + timedelta(days=config.HOLD_PICKUP_DAYS), held=cid):
                self.set_copy_status(cid, "Reserved")

        # History. Fulfilled: the member reserved the title shortly before borrowing it.
        for lid, cid, book_id, mid, out, due, returned, cost in self.rng.sample(
                self.returned_loans, min(40, len(self.returned_loans))):
            placed = max(self.member_rows[mid]["registered"], out - timedelta(days=self.rng.randint(3, 20)))
            notified = max(placed, out - timedelta(days=self.rng.randint(0, 2)))
            self.add("reservations", "reservation_id", member_id=mid, book_id=book_id, reservation_date=placed,
                     expiration_date=notified + timedelta(days=config.HOLD_PICKUP_DAYS),
                     reservation_status="Fulfilled", notification_date=notified, held_copy_id=None)
        # Cancelled by the member, or Expired after notification without pickup.
        for status in ["Cancelled"] * 10 + ["Expired"] * 10:
            mid = self.rng.choice(list(self.member_rows))
            placed = self.rand_date(max(self.member_rows[mid]["registered"], self.history_start),
                                    self.today - timedelta(days=30))
            notified = placed + timedelta(days=self.rng.randint(2, 10)) if status == "Expired" else None
            self.add("reservations", "reservation_id", member_id=mid,
                     book_id=self.rng.choice(self.book_ids[:CIRCULATING_TITLES]), reservation_date=placed,
                     expiration_date=(notified or placed) + timedelta(days=config.HOLD_PICKUP_DAYS),
                     reservation_status=status, notification_date=notified, held_copy_id=None)


    def long_overdue_examples(self):
        """Added 2026-12-05: a few books 90+ days overdue, so the 90-day rule can be tried.

        The normal loan history never runs that late, so these are added at the
        end with their own random numbers: everything generated above stays
        exactly as it was. Each goes to an Active member with no books out and
        no unpaid fines, on a copy that has never been lent.
        """
        rng = random.Random(f"long-overdue-{self.today.isoformat()}")
        lent = {loan["copy_id"] for loan in self.rows["loans"]}
        copies = [c for c in self.rows["book_copies"]
                  if c["copy_status"] == "Available" and c["copy_id"] not in lent
                  and c["book_id"] not in set(self.book_ids[:CIRCULATING_TITLES])]
        has_open = {l["member_id"] for l in self.rows["loans"] if l["return_date"] is None}
        loan_member = {l["loan_id"]: l["member_id"] for l in self.rows["loans"]}
        owes = {loan_member[f["loan_id"]] for f in self.rows["fines"]
                if f["payment_status"] in ("Unpaid", "Partially Paid")}
        for days_overdue in (95, 120, 150):
            due = self.today - timedelta(days=days_overdue)
            out = due - timedelta(days=config.LOAN_DAYS)
            ok = sorted(m for m in self.members_who_could_borrow(out)
                        if self.member_rows[m]["status"] == "Active" and m not in has_open and m not in owes
                        and m in self.members_who_could_borrow(self.today))
            member = rng.choice(ok)
            copy = rng.choice(copies)
            copies.remove(copy)
            has_open.add(member)
            working = sorted(sid for sid, hired, left in self.staff_rows if hired <= out and (left is None or out < left))
            self.add("loans", "loan_id", copy_id=copy["copy_id"], member_id=member, checkout_date=out, due_date=due,
                     return_date=None, renewal_count=0, loan_status="Checked Out",
                     checked_out_by=rng.choice(working), returned_to=None)
            self.set_copy_status(copy["copy_id"], "On Loan")

    def book_prices(self):
        """Added 2026-12-05: one made-up retail price per book; every copy's replacement cost is that price.

        Uses its own random numbers, so nothing generated before changes. Fines
        already charged for lost or damaged copies keep the amounts they were
        charged at (prices change over time, as in a real library).
        """
        rng = random.Random(f"book-prices-{self.today.isoformat()}")
        childrens = self.category_ids["Children's Literature"]
        category = {d["book_id"]: d["category_id"] for d in self.rows["book_details"]}
        weights = [w for _, w, _ in PRICE_FORMATS]
        self.book_price = {}
        for book_id in self.book_ids:
            if category[book_id] == childrens:
                price = rng.choice(CHILDRENS_PRICES)
            else:
                price = rng.choice(rng.choices(PRICE_FORMATS, weights)[0][2])
            self.book_price[book_id] = price
        for copy in self.rows["book_copies"]:
            copy["replacement_cost"] = self.book_price[copy["book_id"]]

    def past_purchases(self):
        """Added 2026-12-05: books members bought after keeping them 90+ days overdue.

        Each gets the loan (now Purchased), the copy (now Sold), the $10.00
        overdue fine that had built up (wiped when the book was bought, so
        Waived), the audit record of that wipe, and the purchase at the book's
        price: mostly paid, a couple partly paid, one not yet paid. Uses its own
        random numbers and never touches the members the frontend guide uses.
        """
        rng = random.Random(f"past-purchases-{self.today.isoformat()}")
        lent = {loan["copy_id"] for loan in self.rows["loans"]}
        circulating = set(self.book_ids[:CIRCULATING_TITLES])
        copies = [c for c in self.rows["book_copies"]
                  if c["copy_status"] == "Available" and c["copy_id"] not in lent and c["book_id"] in circulating]
        statuses = ["Paid"] * 9 + ["Partially Paid"] * 2 + ["Unpaid"]
        for i, status in enumerate(statuses):
            bought_days_ago = rng.randint(2, 200) if status != "Unpaid" else rng.randint(1, 10)
            bought = self.today - timedelta(days=bought_days_ago)
            due = bought - timedelta(days=rng.randint(90, 120))
            out = due - timedelta(days=config.LOAN_DAYS)
            members = sorted(m for m in self.members_who_could_borrow(out)
                             if m not in GUIDE_MEMBERS and self.member_rows[m]["status"] == "Active"
                             and m in self.members_who_could_borrow(self.today))
            member = rng.choice(members)
            copy = rng.choice(copies)
            copies.remove(copy)
            staff = sorted(sid for sid, hired, left in self.staff_rows
                           if hired <= bought and (left is None or bought < left))
            seller = rng.choice(staff)
            loan_id = self.add("loans", "loan_id", copy_id=copy["copy_id"], member_id=member, checkout_date=out,
                               due_date=due, return_date=None, renewal_count=0, loan_status="Purchased",
                               checked_out_by=rng.choice(staff), returned_to=None)
            self.set_copy_status(copy["copy_id"], "Sold")
            fine_id = self.add("fines", "fine_id", loan_id=loan_id, fine_type="Overdue",
                               fine_date=due + timedelta(days=1), amount_assessed=config.FINE_CAP,
                               amount_paid=Decimal("0.00"), payment_status="Waived", payment_date=None)
            price = copy["replacement_cost"]
            if status == "Paid":
                paid, paid_on = price, min(self.today, bought + timedelta(days=rng.randint(0, 14)))
            elif status == "Partially Paid":
                paid = (price * Decimal(str(rng.choice([0.25, 0.5, 0.75])))).quantize(Decimal("0.01"))
                paid_on = min(self.today, bought + timedelta(days=rng.randint(0, 14)))
            else:
                paid, paid_on = Decimal("0.00"), None
            purchase_id = self.add("purchases", "purchase_id", loan_id=loan_id, member_id=member,
                                   copy_id=copy["copy_id"], purchase_date=bought, price=price, amount_paid=paid,
                                   payment_status=status, payment_date=paid_on, sold_by=seller)
            self.add("fee_overrides", "override_id", fine_id=fine_id, purchase_id=None, staff_id=seller,
                     override_date=bought, action="Wiped: book purchased", old_amount=config.FINE_CAP,
                     new_amount=Decimal("0.00"),
                     reason=f"The member bought the book (purchase {purchase_id}), which wipes its fines.")


# --- Writing the files ---------------------------------------------------------

def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def readable_columns(g: Generator) -> dict[str, dict[int, dict]]:
    """The extra, human-only columns for each table, keyed by the row's id."""
    titles = {b["book_id"]: b["title"] for b in g.catalog["books"]}
    names = {m["member_id"]: f"{m['first_name']} {m['last_name']}" for m in g.rows["members"]}
    categories = {c["category_id"]: c["category_name"] for c in g.rows["categories"]}
    publishers = {p["publisher_id"]: p["publisher_name"] for p in g.rows["publishers"]}
    copies = {c["copy_id"]: c for c in g.rows["book_copies"]}
    loans = {l["loan_id"]: l for l in g.rows["loans"]}
    return {
        "book_details": {r["book_id"]: {"title": titles[r["book_id"]], "category_name": categories[r["category_id"]],
                                        "publisher_name": publishers[r["publisher_id"]]} for r in g.rows["book_details"]},
        "memberships": {r["membership_id"]: {"member_name": names[r["member_id"]]} for r in g.rows["memberships"]},
        "book_copies": {r["copy_id"]: {"title": titles[r["book_id"]]} for r in g.rows["book_copies"]},
        "loans": {r["loan_id"]: {"barcode": copies[r["copy_id"]]["barcode"],
                                 "title": titles[copies[r["copy_id"]]["book_id"]],
                                 "member_name": names[r["member_id"]]} for r in g.rows["loans"]},
        "fines": {r["fine_id"]: {"member_name": names[loans[r["loan_id"]]["member_id"]],
                                 "title": titles[copies[loans[r["loan_id"]]["copy_id"]]["book_id"]]}
                  for r in g.rows["fines"]},
        "reservations": {r["reservation_id"]: {"member_name": names[r["member_id"]], "title": titles[r["book_id"]]}
                         for r in g.rows["reservations"]},
        "purchases": {r["purchase_id"]: {"member_name": names[r["member_id"]],
                                         "title": titles[copies[r["copy_id"]]["book_id"]]}
                      for r in g.rows["purchases"]},
    }


def write_files(out_dir: Path, seed_number: int, as_of: date, books_csv: Path | None = None) -> dict[str, int]:
    """Generate the fake data and write one CSV per table into out_dir. Returns row counts."""
    g = Generator(seed_number, as_of, read_catalog(books_csv or config.BOOKS_CSV)).run()
    extras = readable_columns(g)
    out_dir.mkdir(parents=True, exist_ok=True)
    for table, cols in COLUMNS.items():
        extra_cols = READABLE.get(table, [])
        # utf-8-sig adds a marker that tells Excel the file is UTF-8, so names and titles with accents show correctly.
        with open(out_dir / f"{table}.csv", "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(cols + extra_cols)
            for row in g.rows[table]:
                extra = extras.get(table, {}).get(row[cols[0]], {})
                w.writerow([_cell(row[c]) for c in cols] + [_cell(extra.get(c)) for c in extra_cols])
    (out_dir / ABOUT_FILE).write_text(json.dumps({"as_of": as_of.isoformat(), "seed": seed_number}, indent=2) + "\n",
                                      encoding="utf-8", newline="\n")
    return {t: len(g.rows[t]) for t in COLUMNS}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, default=2026, help="a different number gives different people and loans")
    parser.add_argument("--as-of", type=date.fromisoformat, default=None, help="the 'today' of the data (YYYY-MM-DD)")
    parser.add_argument("--out", type=Path, default=SAMPLE_DIR)
    args = parser.parse_args()
    counts = write_files(args.out, args.seed, args.as_of or clock.today())
    print(f"Wrote {args.out}: " + ", ".join(f"{n} {t}" for t, n in counts.items()))


if __name__ == "__main__":
    main()
