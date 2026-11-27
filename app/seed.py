"""Fill an empty database with the 10,000 books from books.csv plus sample library data.

The API runs this by itself the first time it starts. To wipe everything and
start over (inside Docker):

    docker compose exec api python -m app.seed --reset

What gets loaded:
  * books.csv (goodbooks-10k): every book, its authors, and its ISBNs repaired
    with the Week 4 rules (isbn.py). The CSV's book_id order is popularity,
    so book 1 is the most-rated book.
  * Made-up sample data, built the same way as Week 2's sample_data.py and
    link_books.py: 10 categories, 10 publishers, 6 staff, 300 members with
    membership history, 1-3 copies of every book, about 18 months of loans for
    the 2,000 most popular titles, fines and reservations. People, emails
    (@example.com) and phone numbers (555-01xx) are invented. Publishers and
    categories are NOT real facts about the books: books.csv doesn't have them.

The same --seed number always produces the same data (relative to today's date).
"""
import argparse
import csv
import random
import re
from datetime import date, timedelta
from decimal import Decimal

from psycopg import Connection

from app import clock, config, db, isbn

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

# Scale (Week 2 had 300 books and 40 members; this loads all 10,000 books).
MEMBER_COUNT = 300
CIRCULATING_TITLES = 2000      # loan history only for the most popular titles
HISTORY_DAYS = 540             # about 18 months of loans

SUFFIXES = {'Jr.', 'Jr', 'Sr.', 'Sr', 'II', 'III', 'IV'}
PARTICLES = {'de', 'De', 'da', 'Da', 'del', 'della', 'di', 'Di', 'du', 'Du', 'la', 'La',
             'le', 'Le', 'van', 'Van', 'von', 'Von', 'der', 'den', 'ten', 'St.'}

TABLES = ["fines", "reservations", "loans", "memberships", "book_copies", "book_authors",
          "books", "authors", "members", "staff", "publishers", "categories"]


# --- Helpers from Week 2 load_books.py ------------------------------------------

def split_name(full_name: str) -> tuple[str | None, str]:
    """'Ursula K. Le Guin' -> ('Ursula K.', 'Le Guin'); 'Homer' -> (None, 'Homer')."""
    parts = full_name.split()
    if len(parts) == 1:
        return None, parts[0]
    last = [parts.pop()]
    if last[0] in SUFFIXES and len(parts) > 1:
        last.insert(0, parts.pop())
    while len(parts) > 1 and parts[-1] in PARTICLES:
        last.insert(0, parts.pop())
    return ' '.join(parts), ' '.join(last)


def clean_year(raw: str) -> int | None:
    """'2008.0' -> 2008. Ancient works have negative years, which the schema refuses; store as unknown."""
    if not raw.strip():
        return None
    year = int(float(raw))
    return year if year > 0 else None


def pick_category(text: str, rng: random.Random) -> str:
    for name, pattern in CATEGORY_PATTERNS:
        if pattern.search(text):
            return name
    return rng.choices(list(FALLBACK_WEIGHTS), list(FALLBACK_WEIGHTS.values()))[0]


def add_year(d: date) -> date:
    try:
        return d.replace(year=d.year + 1)
    except ValueError:  # 29 February
        return d.replace(year=d.year + 1, day=28)


# --- Database helpers -------------------------------------------------------

def is_empty(conn: Connection) -> bool:
    return conn.execute("SELECT NOT EXISTS (SELECT 1 FROM books) AS empty").fetchone()["empty"]


def reset(conn: Connection) -> None:
    """Delete every row in every table and restart the id counters at 1."""
    conn.execute(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE")


def insert_many(conn: Connection, table: str, rows: list[dict]) -> None:
    """Insert rows that already carry their own ids.

    OVERRIDING SYSTEM VALUE lets us choose the ids ourselves (normally
    PostgreSQL picks them), so the generator can link loans to copies to
    members without asking the database for every new id.
    """
    if not rows:
        return
    cols = list(rows[0])
    sql = (f"INSERT INTO {table} ({', '.join(cols)}) OVERRIDING SYSTEM VALUE "
           f"VALUES ({', '.join(f'%({c})s' for c in cols)})")
    with conn.cursor() as cur:
        cur.executemany(sql, rows)


def fix_id_counters(conn: Connection) -> None:
    """After choosing ids ourselves, move each id counter past the highest one used."""
    for table, col in [("categories", "category_id"), ("publishers", "publisher_id"), ("authors", "author_id"),
                       ("staff", "staff_id"), ("members", "member_id"), ("books", "book_id"),
                       ("book_copies", "copy_id"), ("memberships", "membership_id"), ("loans", "loan_id"),
                       ("fines", "fine_id"), ("reservations", "reservation_id")]:
        conn.execute(f"SELECT setval(pg_get_serial_sequence('{table}', '{col}'), "
                     f"COALESCE((SELECT max({col}) FROM {table}), 0) + 1, false)")


# --- The generator ----------------------------------------------------------

class Generator:
    def __init__(self, seed: int, today: date):
        self.rng = random.Random(seed)
        self.today = today
        self.history_start = today - timedelta(days=HISTORY_DAYS)
        self.rows: dict[str, list[dict]] = {t: [] for t in TABLES}
        self.next_id: dict[str, int] = {}

    def add(self, table: str, id_col: str, **cols) -> int:
        new_id = self.next_id.get(table, 1)
        self.next_id[table] = new_id + 1
        self.rows[table].append({id_col: new_id, **cols})
        return new_id

    def rand_date(self, start: date, end: date) -> date:
        return start + timedelta(days=self.rng.randint(0, max(0, (end - start).days)))

    # -- catalog ---------------------------------------------------------------

    def reference_data(self):
        self.category_ids = {name: self.add("categories", "category_id", category_name=name, description=desc)
                             for name, desc in CATEGORIES}
        self.publisher_ids = [self.add("publishers", "publisher_id", publisher_name=n, city=c, state=s,
                                       country=co, website=w) for n, c, s, co, w in PUBLISHERS]

    def books(self, csv_path):
        with open(csv_path, encoding="utf-8", newline="") as f:
            records = list(csv.DictReader(f))
        records.sort(key=lambda r: int(r["book_id"]))   # popularity order
        authors: dict[tuple, int] = {}
        seen_isbn, seen_isbn13 = set(), set()
        self.book_ids: list[int] = []
        for r in records:
            fixed = isbn.resolve(r["isbn"], r["isbn13"])
            isbn10 = fixed.isbn if fixed.isbn not in seen_isbn else None
            isbn13 = fixed.isbn13 if fixed.isbn13 not in seen_isbn13 else None
            seen_isbn.add(isbn10)
            seen_isbn13.add(isbn13)
            names = list(dict.fromkeys(n.strip() for n in r["authors"].split(",") if n.strip()))
            book_id = self.add(
                "books", "book_id",
                isbn=isbn10, isbn13=isbn13, title=r["title"].strip(),
                publication_year=clean_year(r["original_publication_year"]),
                publisher_id=self.rng.choice(self.publisher_ids),
                category_id=self.category_ids[pick_category(f"{r['title']} | {', '.join(names)}", self.rng)],
                language=r["language_code"].strip() or None,
                date_added=self.rand_date(self.today - timedelta(days=6 * 365), self.today - timedelta(days=400)),
                goodreads_book_id=int(r["goodreads_book_id"]),
                average_rating=Decimal(r["average_rating"]) if r["average_rating"].strip() else None,
                ratings_count=int(r["ratings_count"]) if r["ratings_count"].strip() else None,
                image_url=r["image_url"].strip() or None,
                small_image_url=r["small_image_url"].strip() or None,
            )
            self.book_ids.append(book_id)
            linked = set()
            for name in names:
                first, last = split_name(name)
                key = (first, last)
                if key not in authors:
                    authors[key] = self.add("authors", "author_id", first_name=first, last_name=last)
                if authors[key] in linked:   # two spellings that resolve to the same author
                    continue
                linked.add(authors[key])
                self.rows["book_authors"].append(
                    {"book_id": book_id, "author_id": authors[key], "author_order": len(linked)})

    # -- people ----------------------------------------------------------------

    def staff(self):
        self.staff_rows = []   # (staff_id, hired, left)
        for first, last, title, hired_ago, status in STAFF:
            hired = self.today - timedelta(days=hired_ago)
            sid = self.add("staff", "staff_id", first_name=first, last_name=last, job_title=title,
                           email=f"{first[0].lower()}{last.lower()}@library.example.com",
                           hire_date=hired, staff_status=status)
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
        """Back-to-back yearly periods from registration (Week 2 rules)."""
        fee = config.MEMBERSHIP_FEES[mtype]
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
                     expiration_date=end, membership_status=status, fee_paid=fee, payment_date=start)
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
                cost = Decimal(str(round(self.rng.uniform(8, 35), 2)))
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
                                 and open_count.get(m, 0) < config.MAX_OPEN_LOANS]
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
            status, paid = "Unpaid", Decimal("0")
        else:
            status, paid = "Waived", Decimal("0")
        if status == "Partially Paid" and not (0 < paid < amount):
            status, paid = "Unpaid", Decimal("0")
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
        available = [(c["copy_id"], c["book_id"]) for c in self.rows["book_copies"]
                     if c["copy_status"] == "Available" and c["book_id"] in set(self.book_ids[:CIRCULATING_TITLES])]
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


def seed(conn: Connection, csv_path=None, seed_number: int = 2026, today: date | None = None) -> dict[str, int]:
    """Load everything into an empty database. Returns how many rows went into each table."""
    if not is_empty(conn):
        raise RuntimeError("The database already has books; use --reset to start over.")
    g = Generator(seed_number, today or clock.today())
    g.reference_data()
    g.books(csv_path or config.BOOKS_CSV)
    g.staff()
    g.members()
    g.copies()
    g.loans()
    g.fines()
    g.reservations()

    # Copies go in as Available first, so the loans triggers in schema.sql
    # accept the loans and mark the open ones On Loan, exactly as a real
    # checkout would. Then each copy gets its final status (Lost, Damaged,
    # Reserved...). All database rules stay switched on the whole time.
    final_status = {c["copy_id"]: c["copy_status"] for c in g.rows["book_copies"]}
    for table in ["categories", "publishers", "authors", "books", "book_authors", "staff", "members",
                  "memberships"]:
        insert_many(conn, table, g.rows[table])
    insert_many(conn, "book_copies", [{**c, "copy_status": "Available"} for c in g.rows["book_copies"]])
    insert_many(conn, "loans", g.rows["loans"])
    with conn.cursor() as cur:
        cur.executemany("UPDATE book_copies SET copy_status = %s WHERE copy_id = %s AND copy_status <> %s",
                        [(s, cid, s) for cid, s in final_status.items() if s != "Available"])
    insert_many(conn, "fines", g.rows["fines"])
    insert_many(conn, "reservations", g.rows["reservations"])
    fix_id_counters(conn)
    return {t: len(g.rows[t]) for t in ["books", "authors", "book_copies", "members", "staff", "memberships",
                                         "loans", "fines", "reservations"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reset", action="store_true", help="delete ALL data first, then load fresh sample data")
    parser.add_argument("--seed", type=int, default=2026, help="a different number gives different sample people/loans")
    args = parser.parse_args()
    db.open_pool()
    try:
        with db.connection() as conn:
            db.apply_schema(conn)
            if args.reset:
                reset(conn)
            if not is_empty(conn):
                print("The database already has data; nothing changed. Add --reset to start over.")
                return
            counts = seed(conn, seed_number=args.seed)
        print("Loaded " + ", ".join(f"{n} {t}" for t, n in counts.items()))
    finally:
        db.close_pool()


if __name__ == "__main__":
    main()
