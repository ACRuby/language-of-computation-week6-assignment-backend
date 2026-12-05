-- Library database schema (PostgreSQL)
--
-- This is the Week 2 ERD (12 tables) moved from SQLite to PostgreSQL.
-- The API runs this file every time it starts. Every statement uses
-- IF NOT EXISTS / OR REPLACE, so running it again never drops or changes data.
--
-- What changed from the Week 2 SQLite version:
--   * Names are snake_case (book_id, not BookID). PostgreSQL folds unquoted
--     names to lower case, so BookID would silently become bookid.
--   * Ids use GENERATED ALWAYS AS IDENTITY (PostgreSQL's auto-number).
--   * Dates are real DATE columns, so the "is this a real date?" CHECKs from
--     SQLite are no longer needed: PostgreSQL refuses 2026-02-30 on its own.
--   * Money is NUMERIC(10,2): exactly two decimal places, never rounded like a float.
--   * Triggers are written in PL/pgSQL instead of SQLite's trigger syntax.
--   * Books gain columns from books.csv that the screens need: isbn13,
--     goodreads_book_id, average_rating, ratings_count, image_url, small_image_url.
--
-- Foreign keys use ON DELETE RESTRICT, so history (loans, fines, memberships,
-- reservations) can't be deleted out from under a book or member. Retire
-- records with their status column instead of deleting them.

-- ---------------------------------------------------------------------------
-- Lookup / reference tables
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS categories (
    category_id   INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    category_name TEXT NOT NULL UNIQUE CHECK (length(trim(category_name)) > 0),
    description   TEXT
);

CREATE TABLE IF NOT EXISTS publishers (
    publisher_id   INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    publisher_name TEXT NOT NULL CHECK (length(trim(publisher_name)) > 0),
    city           TEXT,
    state          TEXT,
    country        TEXT,
    website        TEXT
);

CREATE TABLE IF NOT EXISTS authors (
    author_id   INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    first_name  TEXT,
    last_name   TEXT,
    birth_year  INTEGER,
    death_year  INTEGER,
    nationality TEXT,
    -- An author needs at least one name part (single-name authors, e.g. "Homer").
    CHECK (first_name IS NOT NULL OR last_name IS NOT NULL),
    CHECK (death_year IS NULL OR birth_year IS NULL OR death_year >= birth_year)
);

CREATE TABLE IF NOT EXISTS staff (
    staff_id     INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    first_name   TEXT NOT NULL CHECK (length(trim(first_name)) > 0),
    last_name    TEXT NOT NULL CHECK (length(trim(last_name)) > 0),
    email        TEXT,
    job_title    TEXT,
    hire_date    DATE,
    staff_status TEXT NOT NULL DEFAULT 'Active' CHECK (staff_status IN ('Active', 'Inactive')),
    -- Supervisors may override (change or waive) a fee, with a written reason.
    is_supervisor BOOLEAN NOT NULL DEFAULT false
);
ALTER TABLE staff ADD COLUMN IF NOT EXISTS is_supervisor BOOLEAN NOT NULL DEFAULT false;

CREATE TABLE IF NOT EXISTS members (
    member_id       INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    first_name      TEXT NOT NULL CHECK (length(trim(first_name)) > 0),
    last_name       TEXT NOT NULL CHECK (length(trim(last_name)) > 0),
    -- Not UNIQUE: family members may share one email address.
    email           TEXT,
    phone           TEXT,
    street_address  TEXT,
    city            TEXT,
    state           TEXT,
    postal_code     TEXT,
    date_registered DATE NOT NULL DEFAULT CURRENT_DATE,
    member_status   TEXT NOT NULL DEFAULT 'Active'
                    CHECK (member_status IN ('Active', 'Inactive', 'Suspended', 'Expired'))
);

-- ---------------------------------------------------------------------------
-- Catalog
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS books (
    book_id           INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    isbn              TEXT UNIQUE,   -- ISBN-10; UNIQUE still allows many NULLs
    isbn13            TEXT UNIQUE,
    title             TEXT NOT NULL CHECK (length(trim(title)) > 0),
    publication_year  INTEGER CHECK (publication_year IS NULL OR publication_year > 0),
    publisher_id      INTEGER REFERENCES publishers (publisher_id) ON DELETE RESTRICT,
    category_id       INTEGER REFERENCES categories (category_id)  ON DELETE RESTRICT,
    edition           TEXT,
    language          TEXT,
    page_count        INTEGER CHECK (page_count IS NULL OR page_count > 0),
    date_added        DATE NOT NULL DEFAULT CURRENT_DATE,
    -- From books.csv (goodbooks-10k):
    goodreads_book_id INTEGER UNIQUE,
    average_rating    NUMERIC(3,2) CHECK (average_rating IS NULL OR average_rating BETWEEN 0 AND 5),
    ratings_count     INTEGER CHECK (ratings_count IS NULL OR ratings_count >= 0),
    image_url         TEXT,
    small_image_url   TEXT
);

CREATE TABLE IF NOT EXISTS book_authors (
    book_id      INTEGER NOT NULL REFERENCES books (book_id)     ON DELETE RESTRICT,
    author_id    INTEGER NOT NULL REFERENCES authors (author_id) ON DELETE RESTRICT,
    author_order INTEGER NOT NULL DEFAULT 1 CHECK (author_order > 0),
    PRIMARY KEY (book_id, author_id),
    -- Two authors can't both be "first" on the same book.
    UNIQUE (book_id, author_order)
);

CREATE TABLE IF NOT EXISTS book_copies (
    copy_id          INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    book_id          INTEGER NOT NULL REFERENCES books (book_id) ON DELETE RESTRICT,
    barcode          TEXT NOT NULL UNIQUE CHECK (length(trim(barcode)) > 0),
    acquisition_date DATE,
    condition        TEXT,
    shelf_location   TEXT,
    replacement_cost NUMERIC(10,2) CHECK (replacement_cost IS NULL OR replacement_cost >= 0),
    copy_status      TEXT NOT NULL DEFAULT 'Available'
                     CONSTRAINT book_copies_copy_status_check
                     CHECK (copy_status IN ('Available', 'On Loan', 'Lost',
                                            'Damaged', 'In Repair', 'Reserved', 'Sold'))
);

-- ---------------------------------------------------------------------------
-- Membership and circulation
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS memberships (
    membership_id     INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    member_id         INTEGER NOT NULL REFERENCES members (member_id) ON DELETE RESTRICT,
    membership_type   TEXT NOT NULL
                      CHECK (membership_type IN ('Adult', 'Senior', 'Student', 'Child',
                                                 'Family', 'Free Community Membership')),
    start_date        DATE NOT NULL,
    expiration_date   DATE CHECK (expiration_date IS NULL OR expiration_date >= start_date),
    membership_status TEXT NOT NULL DEFAULT 'Active'
                      CHECK (membership_status IN ('Active', 'Expired', 'Suspended', 'Cancelled'))
);
-- A public library: membership is free (2026-12-05), so the week 2 fee and
-- payment-date columns are removed from databases created before then.
ALTER TABLE memberships DROP COLUMN IF EXISTS fee_paid;
ALTER TABLE memberships DROP COLUMN IF EXISTS payment_date;

CREATE TABLE IF NOT EXISTS loans (
    loan_id        INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    copy_id        INTEGER NOT NULL REFERENCES book_copies (copy_id) ON DELETE RESTRICT,
    member_id      INTEGER NOT NULL REFERENCES members (member_id)   ON DELETE RESTRICT,
    checkout_date  DATE NOT NULL DEFAULT CURRENT_DATE,
    due_date       DATE NOT NULL CHECK (due_date >= checkout_date),
    -- NULL while the book is still out.
    return_date    DATE CHECK (return_date IS NULL OR return_date >= checkout_date),
    renewal_count  INTEGER NOT NULL DEFAULT 0 CHECK (renewal_count >= 0),
    -- The API never stores 'Overdue': it works overdue out from the dates each
    -- time (see vw_current_overdue_loans), so it can't go stale. The value is
    -- kept in the list to match the ERD.
    loan_status    TEXT NOT NULL DEFAULT 'Checked Out'
                   CONSTRAINT loans_loan_status_check
                   CHECK (loan_status IN ('Checked Out', 'Overdue', 'Returned', 'Lost', 'Purchased')),
    -- NULL = unknown staff member or self-service checkout/return.
    checked_out_by INTEGER REFERENCES staff (staff_id) ON DELETE RESTRICT,
    returned_to    INTEGER REFERENCES staff (staff_id) ON DELETE RESTRICT,
    -- A returned loan must have a return date, and an unreturned one must not.
    CHECK ((loan_status = 'Returned') = (return_date IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS fines (
    fine_id         INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    loan_id         INTEGER NOT NULL REFERENCES loans (loan_id) ON DELETE RESTRICT,
    fine_type       TEXT NOT NULL CHECK (fine_type IN ('Overdue', 'Lost Book', 'Damaged Book', 'Other')),
    fine_date       DATE NOT NULL DEFAULT CURRENT_DATE,
    amount_assessed NUMERIC(10,2) NOT NULL CHECK (amount_assessed >= 0),
    -- No credits/refunds: payments can't exceed the charge.
    amount_paid     NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (amount_paid >= 0 AND amount_paid <= amount_assessed),
    payment_status  TEXT NOT NULL DEFAULT 'Unpaid'
                    CHECK (payment_status IN ('Unpaid', 'Partially Paid', 'Paid', 'Waived')),
    payment_date    DATE CHECK (payment_date IS NULL OR payment_date >= fine_date),
    -- Keep the status consistent with the amounts. Waived is allowed at any
    -- paid amount; its outstanding balance is treated as 0.
    CHECK (payment_status = 'Waived'
        OR (payment_status = 'Unpaid'         AND amount_paid = 0)
        OR (payment_status = 'Partially Paid' AND amount_paid > 0 AND amount_paid < amount_assessed)
        OR (payment_status = 'Paid'           AND amount_paid = amount_assessed))
);

CREATE TABLE IF NOT EXISTS reservations (
    reservation_id     INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    member_id          INTEGER NOT NULL REFERENCES members (member_id) ON DELETE RESTRICT,
    book_id            INTEGER NOT NULL REFERENCES books (book_id)     ON DELETE RESTRICT,
    reservation_date   DATE NOT NULL DEFAULT CURRENT_DATE,
    expiration_date    DATE CHECK (expiration_date IS NULL OR expiration_date >= reservation_date),
    reservation_status TEXT NOT NULL DEFAULT 'Waiting'
                       CHECK (reservation_status IN ('Waiting', 'Ready for Pickup', 'Fulfilled',
                                                     'Cancelled', 'Expired')),
    notification_date  DATE CHECK (notification_date IS NULL OR notification_date >= reservation_date),
    -- The copy set aside for this member while the hold is Ready for Pickup.
    -- (Not in the Week 2 ERD: without it, nothing said WHICH copy was held.)
    held_copy_id       INTEGER REFERENCES book_copies (copy_id) ON DELETE RESTRICT
);

-- A book bought by the member who borrowed it, at the copy's replacement cost.
-- Added 2026-12-05: a book 90 or more days overdue must be returned (and its
-- fines paid) or bought before that member may check out again. The loan
-- becomes 'Purchased' and the copy 'Sold'. The price counts toward the
-- member's fee balance until it is paid.
CREATE TABLE IF NOT EXISTS purchases (
    purchase_id    INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    loan_id        INTEGER NOT NULL UNIQUE REFERENCES loans (loan_id) ON DELETE RESTRICT,
    member_id      INTEGER NOT NULL REFERENCES members (member_id)    ON DELETE RESTRICT,
    copy_id        INTEGER NOT NULL REFERENCES book_copies (copy_id)  ON DELETE RESTRICT,
    purchase_date  DATE NOT NULL DEFAULT CURRENT_DATE,
    price          NUMERIC(10,2) NOT NULL CHECK (price >= 0),
    amount_paid    NUMERIC(10,2) NOT NULL DEFAULT 0 CHECK (amount_paid >= 0 AND amount_paid <= price),
    payment_status TEXT NOT NULL DEFAULT 'Unpaid'
                   CHECK (payment_status IN ('Unpaid', 'Partially Paid', 'Paid')),
    payment_date   DATE CHECK (payment_date IS NULL OR payment_date >= purchase_date),
    sold_by        INTEGER REFERENCES staff (staff_id) ON DELETE RESTRICT,
    CHECK ((payment_status = 'Unpaid'         AND amount_paid = 0)
        OR (payment_status = 'Partially Paid' AND amount_paid > 0 AND amount_paid < price)
        OR (payment_status = 'Paid'           AND amount_paid = price))
);

-- Every change a supervisor makes to a fee (a fine or a book purchase), and
-- every fine wiped because the book was bought. Nothing here is ever changed
-- or deleted: it is the record of who changed what, when and why.
CREATE TABLE IF NOT EXISTS fee_overrides (
    override_id   INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fine_id       INTEGER REFERENCES fines (fine_id)         ON DELETE RESTRICT,
    purchase_id   INTEGER REFERENCES purchases (purchase_id) ON DELETE RESTRICT,
    staff_id      INTEGER REFERENCES staff (staff_id)        ON DELETE RESTRICT,  -- NULL = done by the system
    override_date DATE NOT NULL DEFAULT CURRENT_DATE,
    action        TEXT NOT NULL CHECK (action IN ('Changed amount', 'Waived', 'Wiped: book purchased')),
    old_amount    NUMERIC(10,2) NOT NULL,
    new_amount    NUMERIC(10,2) NOT NULL CHECK (new_amount >= 0),
    reason        TEXT NOT NULL CHECK (length(trim(reason)) > 0),
    CHECK ((fine_id IS NULL) <> (purchase_id IS NULL))   -- about exactly one fee
);
CREATE INDEX IF NOT EXISTS ix_fee_overrides_fine_id ON fee_overrides (fine_id);
CREATE INDEX IF NOT EXISTS ix_fee_overrides_purchase_id ON fee_overrides (purchase_id);

-- Databases created before 2026-12-05 have the old lists of statuses; replace
-- them (safe to repeat: the rows already there all still pass).
ALTER TABLE loans DROP CONSTRAINT IF EXISTS loans_loan_status_check;
ALTER TABLE loans ADD CONSTRAINT loans_loan_status_check
    CHECK (loan_status IN ('Checked Out', 'Overdue', 'Returned', 'Lost', 'Purchased'));
ALTER TABLE book_copies DROP CONSTRAINT IF EXISTS book_copies_copy_status_check;
ALTER TABLE book_copies ADD CONSTRAINT book_copies_copy_status_check
    CHECK (copy_status IN ('Available', 'On Loan', 'Lost', 'Damaged', 'In Repair', 'Reserved', 'Sold'));

-- ---------------------------------------------------------------------------
-- Indexes (a UNIQUE constraint or primary key already gives its own index)
-- ---------------------------------------------------------------------------

CREATE INDEX IF NOT EXISTS ix_books_title        ON books (lower(title));
CREATE INDEX IF NOT EXISTS ix_books_category_id  ON books (category_id);
CREATE INDEX IF NOT EXISTS ix_books_publisher_id ON books (publisher_id);
CREATE INDEX IF NOT EXISTS ix_book_authors_author_id ON book_authors (author_id);
CREATE INDEX IF NOT EXISTS ix_authors_last_name  ON authors (lower(last_name));
CREATE INDEX IF NOT EXISTS ix_book_copies_book_id     ON book_copies (book_id);
CREATE INDEX IF NOT EXISTS ix_book_copies_copy_status ON book_copies (copy_status);
CREATE INDEX IF NOT EXISTS ix_members_last_name ON members (lower(last_name));
CREATE INDEX IF NOT EXISTS ix_members_email     ON members (lower(email));
CREATE INDEX IF NOT EXISTS ix_memberships_member_id ON memberships (member_id);
CREATE INDEX IF NOT EXISTS ix_loans_member_id   ON loans (member_id);
CREATE INDEX IF NOT EXISTS ix_loans_copy_id     ON loans (copy_id);
CREATE INDEX IF NOT EXISTS ix_loans_due_date    ON loans (due_date);
CREATE INDEX IF NOT EXISTS ix_fines_loan_id        ON fines (loan_id);
CREATE INDEX IF NOT EXISTS ix_fines_payment_status ON fines (payment_status);
CREATE INDEX IF NOT EXISTS ix_reservations_member_id ON reservations (member_id);
CREATE INDEX IF NOT EXISTS ix_reservations_book_id   ON reservations (book_id);
CREATE INDEX IF NOT EXISTS ix_purchases_member_id    ON purchases (member_id);

-- ---------------------------------------------------------------------------
-- Business rules enforced with partial unique indexes
-- ---------------------------------------------------------------------------

-- A copy can have at most one unreturned loan; returned loans don't count,
-- so the same copy can be borrowed again and again over time. Lost and
-- purchased loans don't count either. (Dropped and made again each start so
-- databases created before 2026-12-05 get the current rule.)
DROP INDEX IF EXISTS ux_loans_one_active_per_copy;
CREATE UNIQUE INDEX ux_loans_one_active_per_copy
    ON loans (copy_id) WHERE return_date IS NULL AND loan_status NOT IN ('Lost', 'Purchased');

-- A member can hold at most one open reservation per title.
CREATE UNIQUE INDEX IF NOT EXISTS ux_reservations_one_open_per_member_book
    ON reservations (member_id, book_id)
    WHERE reservation_status IN ('Waiting', 'Ready for Pickup');

-- At most one overdue fine per loan, so nothing can double-charge.
CREATE UNIQUE INDEX IF NOT EXISTS ux_fines_one_overdue_per_loan
    ON fines (loan_id) WHERE fine_type = 'Overdue';

-- ---------------------------------------------------------------------------
-- Triggers: keep book_copies.copy_status in step with loans
-- (a CHECK constraint can't look at another table)
-- ---------------------------------------------------------------------------

-- Block a new loan for a copy that is On Loan, Lost, Damaged or In Repair.
-- 'Reserved' is allowed: that's the copy being handed to the member who reserved it.
CREATE OR REPLACE FUNCTION fn_loans_block_unavailable_copy() RETURNS trigger AS $$
BEGIN
    IF NEW.return_date IS NULL AND
       (SELECT copy_status FROM book_copies WHERE copy_id = NEW.copy_id)
           IN ('On Loan', 'Lost', 'Damaged', 'In Repair') THEN
        RAISE EXCEPTION 'Copy % is not available for loan', NEW.copy_id;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE OR REPLACE TRIGGER tr_loans_block_unavailable_copy
    BEFORE INSERT ON loans
    FOR EACH ROW EXECUTE FUNCTION fn_loans_block_unavailable_copy();

-- A new open loan marks the copy On Loan.
CREATE OR REPLACE FUNCTION fn_loans_mark_copy_on_loan() RETURNS trigger AS $$
BEGIN
    IF NEW.return_date IS NULL AND NEW.loan_status NOT IN ('Lost', 'Purchased') THEN
        UPDATE book_copies SET copy_status = 'On Loan' WHERE copy_id = NEW.copy_id;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE OR REPLACE TRIGGER tr_loans_mark_copy_on_loan
    AFTER INSERT ON loans
    FOR EACH ROW EXECUTE FUNCTION fn_loans_mark_copy_on_loan();

-- On return, put the copy back on the shelf (unless staff already marked it
-- Lost/Damaged/In Repair while it was out). A loan marked Lost leaves the copy Lost.
CREATE OR REPLACE FUNCTION fn_loans_sync_copy_on_update() RETURNS trigger AS $$
BEGIN
    IF OLD.return_date IS NULL AND NEW.return_date IS NOT NULL THEN
        UPDATE book_copies SET copy_status = 'Available'
        WHERE copy_id = NEW.copy_id AND copy_status = 'On Loan';
    END IF;
    IF NEW.loan_status = 'Lost' AND OLD.loan_status <> 'Lost' THEN
        UPDATE book_copies SET copy_status = 'Lost' WHERE copy_id = NEW.copy_id;
    END IF;
    IF NEW.loan_status = 'Purchased' AND OLD.loan_status <> 'Purchased' THEN
        UPDATE book_copies SET copy_status = 'Sold' WHERE copy_id = NEW.copy_id;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;

CREATE OR REPLACE TRIGGER tr_loans_sync_copy_on_update
    AFTER UPDATE ON loans
    FOR EACH ROW EXECUTE FUNCTION fn_loans_sync_copy_on_update();

-- ---------------------------------------------------------------------------
-- Views
-- ---------------------------------------------------------------------------

-- Loans that are overdue right now: not yet returned, not lost, due before today.
CREATE OR REPLACE VIEW vw_current_overdue_loans AS
SELECT
    l.loan_id,
    l.member_id,
    m.first_name AS member_first_name,
    m.last_name  AS member_last_name,
    l.copy_id,
    c.barcode,
    c.book_id,
    b.title,
    l.checkout_date,
    l.due_date,
    (CURRENT_DATE - l.due_date) AS days_overdue
FROM loans l
JOIN members     m ON m.member_id = l.member_id
JOIN book_copies c ON c.copy_id   = l.copy_id
JOIN books       b ON b.book_id   = c.book_id
WHERE l.return_date IS NULL
  AND l.loan_status NOT IN ('Lost', 'Purchased')
  AND l.due_date < CURRENT_DATE;
