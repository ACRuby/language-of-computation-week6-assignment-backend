# Database design (ERD)

This is the Week 2 library ERD, all 12 tables, moved from SQLite to
PostgreSQL, plus two tables added on 2026-12-05 (`purchases` and
`fee_overrides`). The full definition, with every rule, is
[`app/schema.sql`](../app/schema.sql).

```mermaid
erDiagram
    publishers |o--o{ books : publishes
    categories |o--o{ books : classifies
    books ||--o{ book_authors : "written by"
    authors ||--o{ book_authors : writes
    books ||--o{ book_copies : "has copies"
    books ||--o{ reservations : "reserved as"
    book_copies |o--o{ reservations : "held for (held_copy_id)"
    members ||--o{ memberships : holds
    members ||--o{ loans : borrows
    members ||--o{ reservations : places
    book_copies ||--o{ loans : "lent in"
    loans ||--o{ fines : incurs
    loans ||--o| purchases : "bought as"
    members ||--o{ purchases : buys
    fines ||--o{ fee_overrides : "changed by"
    purchases ||--o{ fee_overrides : "changed by"
    staff |o--o{ fee_overrides : "approved by (supervisor)"
    staff |o--o{ loans : "checks out (checked_out_by)"
    staff |o--o{ loans : "receives return (returned_to)"

    publishers {
        int publisher_id PK
        text publisher_name
        text city
        text state
        text country
        text website
    }
    categories {
        int category_id PK
        text category_name UK
        text description
    }
    authors {
        int author_id PK
        text first_name
        text last_name
        int birth_year
        int death_year
        text nationality
    }
    books {
        int book_id PK
        text isbn UK "ISBN-10"
        text isbn13 UK "new"
        text title
        int publication_year
        int publisher_id FK
        int category_id FK
        text edition
        text language
        int page_count
        date date_added
        int goodreads_book_id UK "new"
        numeric average_rating "new"
        int ratings_count "new"
        text image_url "new"
        text small_image_url "new"
    }
    book_authors {
        int book_id PK, FK
        int author_id PK, FK
        int author_order
    }
    book_copies {
        int copy_id PK
        int book_id FK
        text barcode UK
        date acquisition_date
        text condition
        text shelf_location
        numeric replacement_cost
        text copy_status
    }
    staff {
        int staff_id PK
        text first_name
        text last_name
        text email
        text job_title
        date hire_date
        text staff_status
        bool is_supervisor "new"
    }
    members {
        int member_id PK
        text first_name
        text last_name
        text email
        text phone
        text street_address
        text city
        text state
        text postal_code
        date date_registered
        text member_status
    }
    memberships {
        int membership_id PK
        int member_id FK
        text membership_type
        date start_date
        date expiration_date
        text membership_status
    }
    loans {
        int loan_id PK
        int copy_id FK
        int member_id FK
        date checkout_date
        date due_date
        date return_date
        int renewal_count
        text loan_status
        int checked_out_by FK
        int returned_to FK
    }
    fines {
        int fine_id PK
        int loan_id FK
        text fine_type
        date fine_date
        numeric amount_assessed
        numeric amount_paid
        text payment_status
        date payment_date
    }
    reservations {
        int reservation_id PK
        int member_id FK
        int book_id FK
        date reservation_date
        date expiration_date
        text reservation_status
        date notification_date
        int held_copy_id FK "new"
    }
    purchases {
        int purchase_id PK
        int loan_id FK, UK
        int member_id FK
        int copy_id FK
        date purchase_date
        numeric price
        numeric amount_paid
        text payment_status
        date payment_date
        int sold_by FK
    }
    fee_overrides {
        int override_id PK
        int fine_id FK
        int purchase_id FK
        int staff_id FK
        date override_date
        text action
        numeric old_amount
        numeric new_amount
        text reason
    }
```

## What changed from Week 2, and why

| Change | Why |
|---|---|
| Names are `snake_case` (`book_id`, not `BookID`) | PostgreSQL turns unquoted names into lower case, so `BookID` would quietly become `bookid`. Lower case with underscores is the PostgreSQL convention, and it is also how the JSON fields are named. |
| Dates are `DATE`, money is `NUMERIC(10,2)` | SQLite stores dates as text and needed `CHECK (date(x, '+0 days') IS x)` to refuse 30 February. PostgreSQL has a real date type that refuses impossible dates by itself. `NUMERIC(10,2)` stores exact cents, never rounded the way a float would be. |
| `books` gained `isbn13`, `goodreads_book_id`, `average_rating`, `ratings_count`, `image_url`, `small_image_url` | They are in `books.csv`, and the frontend needs cover images and ratings to make a catalog worth looking at. Week 2 left them out because SQLite only held the minimum. |
| `reservations.held_copy_id` | Week 2 marked a copy `Reserved` but nothing recorded **which** reservation it was held for. Without it, the API couldn't tell whether the person at the desk is the one the copy is waiting for. |
| The "one open loan per copy" index ignores loans marked `Lost` | Otherwise a lost copy that is later found and put back on the shelf could never be lent again, because its old lost loan would still count as open. |
| `Overdue` is never stored in `loans.loan_status` | It is worked out from the date every time, so it can't go stale. Week 2 already recommended this with its overdue view; the API now follows it everywhere. |
| Triggers rewritten in PL/pgSQL | Same three rules as Week 2: refuse lending an unavailable copy, mark a copy On Loan at checkout, put it back to Available on return (or Lost when the loan is lost, Sold when it is purchased). |
| New table `purchases` (2026-12-05) | A book 90+ days overdue can be bought at its replacement cost; the loan becomes `Purchased` and the copy `Sold`. Its price counts in the member's fee balance until paid. |
| New table `fee_overrides` (2026-12-05) | The record of every fee a supervisor changed or waived (with the required reason), and every fine wiped because the book was bought. |
| `staff.is_supervisor` (2026-12-05) | Only supervisors may override fees. |
| `memberships.fee_paid` and `payment_date` removed (2026-12-05) | A public library: membership is free. |
