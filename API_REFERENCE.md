# API Reference: everything the frontend can do with the Library API

This is the **technical reference** for building the frontend. It is written
mainly for Claude Code (or anyone who codes) to read in full before building
screens: every endpoint, the exact JSON, the rules, and the error formats.

**New to this? Start with [FRONTEND_GUIDE.md](FRONTEND_GUIDE.md)**, the
step-by-step guide in plain language. It tells you what to ask Claude and
what you should see; you don't need to read this file yourself.

**Contents**

1. [The big picture](#1-the-big-picture)
2. [Getting the backend running](#2-getting-the-backend-running)
3. [Rules every request follows](#3-rules-every-request-follows)
4. [The data, in plain language](#4-the-data-in-plain-language)
5. [The library's lending rules](#5-the-librarys-lending-rules)
6. [Endpoint reference](#6-endpoint-reference)
7. [Screens to build](#7-screens-to-build)
8. [Example code](#8-example-code)
9. [Finding good test data](#9-finding-good-test-data)
10. [Gotchas](#10-gotchas)
11. [Notes for Claude Code](#11-notes-for-claude-code)
12. [When the backend changes](#12-when-the-backend-changes)

---

## 1. The big picture

```
 ┌───────────────────────┐   HTTP requests (JSON)   ┌───────────────────────┐      SQL      ┌──────────────┐
 │  Your frontend        │ ───────────────────────▶ │  Library API          │ ────────────▶ │  PostgreSQL  │
 │  (runs in a browser,  │ ◀─────────────────────── │  FastAPI, port 8000   │ ◀──────────── │  database    │
 │   e.g. localhost:5173)│      JSON answers        │  (Docker container)   │               │  (Docker)    │
 └───────────────────────┘                          └───────────────────────┘               └──────────────┘
```

- **You never touch the database.** Everything goes through the API at
  `http://localhost:8000`.
- The API is the **source of truth for the rules**: it refuses a checkout for
  a suspended member, calculates due dates and fines, and manages the
  reservation queue. Your screens **show** these results and **explain**
  refusals. Don't recalculate them yourselves.
- You can use any frontend tool you like (React + Vite, Vue, Svelte, or plain
  HTML + JavaScript). The API allows requests from any origin (CORS is open),
  so any local dev server works.
- **Live documentation:** <http://localhost:8000/docs> lists every endpoint,
  shows the exact JSON shapes, and has a "Try it out" button. If this guide
  and `/docs` ever disagree, `/docs` is right (it is generated from the code).
  The raw machine-readable version is <http://localhost:8000/openapi.json>,
  which you can use to generate TypeScript types if you want to.

## 2. Getting the backend running

Follow the **README.md** in this repository ("Running the backend on your
computer"). In short, with Docker Desktop running:

```bash
git clone https://github.com/ACRuby/language-of-computation-week6-assignment-backend.git
cd language-of-computation-week6-assignment-backend
docker compose up -d --build
```

Then <http://localhost:8000/health> should show `{"status":"ok"}`.

Useful while developing:

- **Reset the data** after you've checked out, returned and deleted things while testing:
  `docker compose exec api python -m app.seed --reset`
- **Get backend updates:** `git pull` then `docker compose up -d --build`

## 3. Rules every request follows

### Base URL

```
http://localhost:8000
```

Put it in one config value (e.g. `VITE_API_URL`), not in every file.

### JSON in, JSON out

- Send bodies as JSON with the header `Content-Type: application/json`.
- Field names are `snake_case`: `book_id`, `due_date`, `member_status`.
- **Ids** are whole numbers.
- **Dates** are strings `"YYYY-MM-DD"` (e.g. `"2026-11-23"`). There are no
  times of day anywhere. Show them in a friendly format, but send them back in
  this format.
- **Money** is a number in dollars: `2.5` means $2.50. Format it with two
  decimals when showing it. When sending an amount, use at most two decimals.
- A missing value is `null` (e.g. a book with no ISBN has `"isbn": null`).
- When you **create** something (POST), send only the fields you have; the
  rest default. When you **change** something (PATCH), send only the fields
  that changed; anything you don't send stays the same.
- The API refuses fields it doesn't know (e.g. a typo like `"titel"`) with 422.

### Status codes

| Code | Meaning | What your screen should do |
|---|---|---|
| `200` | OK | Show the result |
| `201` | Created | Show the new record (it is in the response) |
| `204` | Deleted | No body; remove it from the screen |
| `404` | That id doesn't exist | "Not found" message / page |
| `409` | Refused because of a library rule (e.g. "Member can't check out: Fee balance is $39.24. Pay it down to $25.00 or less to check out.") | **Show the `detail` message to the user.** It is written for people. |
| `422` | The request itself is wrong (missing field, wrong type, bad ISBN) | Show it next to the form field (see below) |
| `500` | Bug in the backend | "Something went wrong"; tell the backend owner, with what you clicked |

### Error bodies

Almost every error looks like this. `detail` is a sentence you can show as-is:

```json
{ "detail": "This copy is being held for another member's reservation." }
```

**One exception:** when FastAPI itself rejects the shape of your request
(missing required field, wrong type, value out of range), `detail` is a
**list**:

```json
{
  "detail": [
    { "type": "missing", "loc": ["body", "title"], "msg": "Field required", "input": {} }
  ]
}
```

`loc` says where the problem is (`["body", "title"]` = the `title` field of
the body; `["query", "page_size"]` = the `?page_size=` parameter). Your error
handler must cope with `detail` being either a string or a list (section 8
has code that does).

### Lists come in pages

Most list endpoints return one page at a time:

```
GET /books?page=2&page_size=20
```

```json
{
  "items": [ ... up to 20 books ... ],
  "total": 10000,
  "page": 2,
  "page_size": 20,
  "pages": 500
}
```

- `page` starts at 1. `page_size` is 1-100 (default 20).
- `total` is how many results match across **all** pages: use it for "Showing
  21-40 of 10,000" and for the page buttons.
- A few short lists are **not** paged and return a plain array: `/categories`,
  `/publishers`, `/staff`, `/books/{id}/copies`, `/members/{id}/memberships`.

## 4. The data, in plain language

The database is the 12-table library ERD from week 2. Here is what each thing
means for the screens.

| Thing | What it is | Key fields |
|---|---|---|
| **Book** | A title in the catalog, e.g. *The Hunger Games*. Not a physical object. | `book_id`, `title`, `authors`, `category`, `publisher`, `image_url`, `average_rating`, `copies_total`, `copies_available` |
| **Copy** | One physical book on a shelf, with a barcode. A book can have several copies. **Loans are of copies, not books.** | `copy_id`, `barcode` (e.g. `LIB100001`), `copy_status`, `shelf_location` |
| **Author** | A person; a book can have several, in cover order | `author_id`, `name` |
| **Category** | A genre (Fiction, Fantasy, Mystery...) | `category_id`, `category_name` |
| **Publisher** | A publishing company | `publisher_id`, `publisher_name` |
| **Member** | A library patron | `member_id`, names, contact details, `member_status` |
| **Membership** | One membership period (usually a year). **Free**: this is a public library, so there are no membership fees. Renewing adds a new one; old ones are history. | `membership_type`, `start_date`, `expiration_date`, `membership_status` |
| **Staff** | A library employee, recorded on checkouts and returns | `staff_id`, names, `job_title`, `staff_status` |
| **Loan** | One checkout of one copy by one member | `checkout_date`, `due_date`, `return_date`, `renewal_count`, `loan_status`, `days_overdue` |
| **Fine** | A charge attached to a loan | `fine_type`, `amount_assessed`, `amount_paid`, `outstanding`, `payment_status` |
| **Reservation** | A member's place in the queue for a **book** (any copy) | `reservation_status`, `queue_position`, `held_copy_barcode`, `expiration_date` |

> **Important:** publishers and categories in the sample data are **made up**:
> `books.csv` doesn't include them, so each book got a random publisher and a
> keyword-guessed genre. Some will look wrong (a thriller in Romance). That is
> expected. Members, staff, loans and fines are invented too. Books, authors,
> ratings and cover images are real (from Goodreads).

### Every status value and what it means

Use these exact strings in filters and comparisons. A colored badge for each
works well.

**`copy_status`** (a physical copy)

| Value | Meaning | Can be checked out? |
|---|---|---|
| `Available` | On the shelf | Yes |
| `On Loan` | Someone has it | No |
| `Reserved` | Set aside on the hold shelf for one member's reservation | Only by that member |
| `Damaged` | Taken out of circulation | No |
| `In Repair` | Being fixed | No |
| `Lost` | Gone | No |
| `Sold` | Bought by the member who had it (a book 90+ days overdue) | No |

**`member_status`**: `Active`, `Inactive` (left), `Suspended` (blocked by staff), `Expired`

**`membership_type`**: `Adult`, `Senior`, `Student`, `Child`, `Family`, `Free Community Membership`
**`membership_status`**: `Active`, `Expired`, `Suspended`, `Cancelled`

**`loan_status`**

| Value | Meaning |
|---|---|
| `Checked Out` | Out, not yet due |
| `Overdue` | Out and past its due date. `days_overdue` says by how much. (Worked out fresh on every request.) |
| `Returned` | Back; `return_date` is set |
| `Lost` | The borrower lost it; a Lost Book fine was charged |
| `Purchased` | The borrower bought it at its replacement cost (only allowed once it was 90+ days overdue); see section 6.10 |

**`fine_type`**: `Overdue`, `Lost Book`, `Damaged Book`, `Other`
**`payment_status`** (fines): `Unpaid`, `Partially Paid`, `Paid`, `Waived` (forgiven by a supervisor, or wiped because the book was bought)
**`payment_status`** (purchases): `Unpaid`, `Partially Paid`, `Paid` (a supervisor can lower a purchase price, but not waive it)
**`action`** (fee overrides): `Changed amount`, `Waived`, `Wiped: book purchased`

**`checkout_rule`** (on a member, from their fee balance): `no limit` (under $20), `one book at a time` ($20 to $25), `blocked` (over $25)

**`reservation_status`**

| Value | Meaning |
|---|---|
| `Waiting` | In the queue; `queue_position` 1 = next in line |
| `Ready for Pickup` | A copy is on the hold shelf for this member (`held_copy_barcode`) until `expiration_date` |
| `Fulfilled` | The member collected it (checked it out) |
| `Cancelled` | Cancelled by the member or staff |
| `Expired` | Not collected in time |

**`staff_status`**: `Active`, `Inactive`

## 5. The library's lending rules

The API enforces all of these. Your screens only need to show the results
and the refusal messages. The numbers are also available from
`GET /rules`, so you can show "Due in 21 days" without typing 21 into your code.

| Rule | Value |
|---|---|
| Loan period | 21 days from checkout |
| **Fee balance** | A member's unpaid fines (waived ones don't count) **plus** unpaid book purchases. Shown as `balance_due`. |
| Fee balance **under $20** | No limit: as many books out as they like |
| Fee balance **$20 to $25** (inclusive) | **One book at a time**: they may check out only when they have nothing out |
| Fee balance **over $25** | **No checkout** until paid down to $25.00 or less. **Exactly $25.00 is allowed.** |
| A book **90 or more days overdue** | **No checkout** until that book is returned **and its fines are paid**, or the member **buys** it at the copy's replacement cost (and pays for it) |
| Renewals per loan | 2, each adding 21 days to the due date |
| A renewal is refused when... | another member is waiting for that book |
| Overdue fine | $0.25 per day late, at most $10.00. It is **updated daily**: from the first day late, the fine exists and grows each day the book is out, and it counts in the fee balance straight away. When the book comes back it stops growing. |
| Buying a book | Only once it is 90+ days overdue, at the copy's replacement cost. **Its unpaid fines are wiped.** |
| Supervisor override | Only staff with `is_supervisor` (in the sample data: **1** Margaret Okafor and **2** Daniel Reyes) may change or waive a fine, or change a purchase price, and **a written reason is required**. Every override is recorded (`GET /fee-overrides`). An overridden fine stops growing daily. |
| Lost book | The loan becomes Lost, the copy Lost, and a Lost Book fine for the copy's replacement cost is charged |
| Who may borrow or reserve | Member status `Active` **and** a membership covering today whose status is `Active` |
| Reservation | Joins the queue for a book. If a copy is on the shelf right now, it's set aside at once (Ready for Pickup). |
| When a copy comes back | If anyone is waiting for that book, the copy goes on the hold shelf for the first in line (becomes `Reserved`) |
| Pickup window | 7 days; after that the hold expires and the copy goes to the next person or back on the shelf |
| Membership fees | **None.** A public library: membership is free |

**These are hard stops.** The backend checks every rule on every checkout
and refuses with **409** and a sentence explaining why, so no screen can
override them. Your screens should warn *before* a checkout is tried (use
the member's `can_borrow`, `borrow_blockers` and `checkout_rule`), disable
the checkout button when `can_borrow` is false, and still show the 409
message if it comes back. The fee rules affect **checkout only**:
reservations and renewals follow the member and membership rules above.

## 6. Endpoint reference

Paths with `{book_id}` etc. mean "put the id here": `/books/42`.
"Paged" means the response is the page object from section 3.

### 6.1 Overview

| Method & path | What it does |
|---|---|
| `GET /health` | `{"status":"ok"}` when the API and database are up. Call it on startup to show a "backend not running" banner if it fails. |
| `GET /rules` | The numbers from section 5, plus `today` (the library's date) |
| `GET /stats` | Counts for a home/dashboard screen |

`GET /stats` example:

```json
{
  "books": 10000, "authors": 5809, "copies": 16782,
  "copies_by_status": {"Available": 16369, "Damaged": 5, "In Repair": 5, "Lost": 8, "On Loan": 385, "Reserved": 10},
  "members": 300,
  "members_by_status": {"Active": 228, "Expired": 33, "Inactive": 17, "Suspended": 22},
  "open_loans": 385, "overdue_loans": 79, "long_overdue_loans": 3,
  "unpaid_fines_total": 2654.94, "unpaid_purchases_total": 0.0,
  "waiting_reservations": 39, "ready_for_pickup": 10
}
```

(Your numbers will differ slightly.)

### 6.2 Books

#### `GET /books`: search and browse the catalog (paged)

| Query parameter | Meaning |
|---|---|
| `q` | Search text: matches title, author name, or an exact ISBN/ISBN-13 |
| `author_id`, `category_id`, `publisher_id` | Only books by that author / in that category / from that publisher |
| `language` | Language code from the data, e.g. `eng`, `en-US`, `spa`, `fre` |
| `available` | `true` = only books with a copy on the shelf now; `false` = none on the shelf |
| `sort` | `popular` (default, most-rated first), `title`, `rating`, `newest`, `oldest`, `recently_added` |
| `page`, `page_size` | Paging |

Each item:

```json
{
  "book_id": 1,
  "title": "The Hunger Games (The Hunger Games, #1)",
  "isbn": "0439023483",
  "isbn13": "9780439023481",
  "publication_year": 2008,
  "language": "eng",
  "average_rating": 4.34,
  "ratings_count": 4780653,
  "image_url": "https://images.gr-assets.com/books/1447303603m/2767052.jpg",
  "small_image_url": "https://images.gr-assets.com/books/1447303603s/2767052.jpg",
  "authors": [{"author_id": 1, "name": "Suzanne Collins"}],
  "category": {"category_id": 3, "category_name": "Science Fiction"},
  "publisher": {"publisher_id": 2, "publisher_name": "HarperCollins Publishers"},
  "copies_total": 1,
  "copies_available": 1
}
```

`category` and `publisher` can be `null` for books your team creates without them.

#### `GET /books/{book_id}`: one book with its copies

Everything above, plus:

```json
{
  "edition": null,
  "page_count": null,
  "date_added": "2022-09-13",
  "goodreads_book_id": 2767052,
  "waiting_reservations": 0,
  "copies": [
    {"copy_id": 1, "book_id": 1, "barcode": "LIB100001", "acquisition_date": "2021-07-09",
     "condition": "Fair", "shelf_location": "H-19", "replacement_cost": 7.99, "copy_status": "Available"}
  ]
}
```

(Books have 1-3 copies each in the sample data.)

#### `POST /books`: add a book → 201 with the book (same shape as GET /books/{id})

```json
{
  "title": "Good Omens",
  "isbn": "0-552-13703-0",
  "publication_year": 1990,
  "category_id": 2,
  "publisher_id": 5,
  "language": "eng",
  "author_ids": [12, 345]
}
```

Only `title` is required. Also accepted: `isbn13`, `edition`, `page_count`,
`image_url`, `small_image_url`. ISBNs are checked with their check digit:
hyphens and spaces are removed, a wrong check digit is a **422**, an ISBN
another book already has is a **409**. If you send only an ISBN-10, the
ISBN-13 is filled in for you. `author_ids` are in cover order; create new
authors first with `POST /authors`.

#### `PATCH /books/{book_id}`: change a book

Send only the fields that change. `author_ids`, if sent, **replaces** the
whole author list.

#### `DELETE /books/{book_id}` → 204

Only works for a book with no copies and no reservations (otherwise **409**,
because deleting it would erase history).

### 6.3 Copies

| Method & path | What it does |
|---|---|
| `GET /books/{book_id}/copies` | That book's copies (plain list) |
| `POST /books/{book_id}/copies` | Add a copy → 201. Body (all optional): `barcode`, `acquisition_date`, `condition`, `shelf_location`, `replacement_cost`. Leave out `barcode` and one is made: `LIB` + a number. |
| `GET /copies` | Find copies (paged). Filters: `barcode` (exact, e.g. `LIB100001`), `book_id`, `status` |
| `GET /copies/{copy_id}` | One copy |
| `PATCH /copies/{copy_id}` | Change details or status (see below) |

A copy from `/copies` also tells you the book title and who has it:

```json
{
  "copy_id": 31, "book_id": 19, "barcode": "LIB100031", "acquisition_date": "2021-08-03",
  "condition": "New", "shelf_location": "G-21", "replacement_cost": 24.99, "copy_status": "On Loan",
  "title": "The Fellowship of the Ring (The Lord of the Rings, #1)",
  "current_loan_id": 76,
  "held_for_reservation_id": null
}
```

**Changing `copy_status` by hand:** you may set `Available`, `Damaged`,
`In Repair` or `Lost`. You may **not** set `On Loan` or `Reserved` (checkouts
and reservations do that), and you can't change the status while the copy is
`On Loan` or `Reserved` (**409**: return it or cancel the hold first). Putting
a copy back to `Available` automatically hands it to the next waiting
reservation, if there is one.

### 6.4 Authors, categories, publishers

| Method & path | What it does |
|---|---|
| `GET /authors?q=rowling` | Search authors by name (paged). Each has `book_count`. |
| `GET /authors/{author_id}` | One author plus `books`: `[{book_id, title, publication_year, small_image_url}]` |
| `POST /authors` | `{"first_name": "Mary", "last_name": "Shelley"}`: at least one of the two names. Optional: `birth_year`, `death_year`, `nationality` |
| `PATCH /authors/{author_id}` | Change fields |
| `DELETE /authors/{author_id}` | Only if they have no books (else 409) |
| `GET /categories` | All categories (plain list) with `book_count`. Good for a genre filter dropdown. |
| `GET /categories/{id}`, `POST /categories`, `PATCH /categories/{id}`, `DELETE /categories/{id}` | Body: `category_name` (unique), `description` |
| `GET /publishers` | All publishers (plain list) with `book_count` |
| `GET /publishers/{id}`, `POST /publishers`, `PATCH /publishers/{id}`, `DELETE /publishers/{id}` | Body: `publisher_name`, `city`, `state`, `country`, `website` |

Names in author responses: `first_name`, `last_name`, and `name` (both joined,
ready to show). Single-name authors like "Homer" have `first_name: null`.

### 6.5 Members and memberships

#### `GET /members`: find members (paged)

`q` searches name, email, phone, or an exact member number. `status` filters
by `member_status`. Sorted by last name.

#### `GET /members/{member_id}`: the member "account" view

```json
{
  "member_id": 95,
  "first_name": "Hana", "last_name": "Adams",
  "email": "hana.adams@example.com", "phone": "555-0189",
  "street_address": "8277 Main St", "city": "Fairview", "state": "OH", "postal_code": "44126",
  "date_registered": "2024-10-28",
  "member_status": "Active",
  "current_membership": {
    "membership_id": 231, "member_id": 95, "membership_type": "Adult",
    "start_date": "2026-10-28", "expiration_date": "2027-10-27",
    "membership_status": "Active"
  },
  "can_borrow": true,
  "borrow_blockers": [],
  "checkout_rule": "no limit",
  "open_loans": 1,
  "overdue_loans": 1,
  "long_overdue_loans": 0,
  "balance_due": 8.0,
  "open_reservations": 0
}
```

- `can_borrow` / `borrow_blockers`: whether a checkout would be allowed right
  now, and every reason why not. **Use these to explain why someone can't
  check out before they try**, and to disable the checkout button. Examples:
  - `["Member status is Suspended.", "Current membership is Suspended."]`
  - `["Fee balance is $39.24. Pay it down to $25.00 or less to check out."]`
  - `["Fee balance is $24.83 ($20.00 or more), so only one book at a time. Return all 2 books already out first."]`
  - `["\"Private #1 Suspect (Private, #2)\" (LIB111768) is 95 days overdue. Return it and pay its fines, or buy it for its replacement cost ($16.99)."]`
  - `["\"The Single Girl's To-Do List\" came back 150 days late. Its fines must be paid first ($10.00 owed)."]`
  - `["The purchase of \"The Dispossessed\" must be paid first ($24.99 still owed)."]`
- `checkout_rule`: `no limit` (owes under $20), `one book at a time` ($20 to
  $25), `blocked` (over $25). Show it next to the balance.
- `long_overdue_loans`: books out 90 or more days overdue (each one blocks
  checkout).
- `current_membership` is `null` when no membership covers today (expired).
- `balance_due` = the fee balance: unpaid fines (waived ones don't count)
  plus unpaid book purchases. It includes today's fines on overdue books
  still out (in the example: an old $2.25 fine plus $5.75 so far on her
  overdue book), so it can go up each day.

| Method & path | What it does |
|---|---|
| `POST /members` | New member → 201 (member view). Required: `first_name`, `last_name`. Optional: `email`, `phone`, `street_address`, `city`, `state`, `postal_code`, and **`membership_type`**: if you send it, a one-year membership starting today is created too, so the member can borrow straight away. |
| `PATCH /members/{member_id}` | Change contact details or `member_status` (e.g. suspend). Members are never deleted. |
| `GET /members/{member_id}/loans?status=open` | Their loans (paged). `status`: `open` (default, includes overdue), `overdue`, `long_overdue`, `returned`, `lost`, `purchased`, `all` |
| `GET /members/{member_id}/fines?unpaid_only=true` | Their fines (paged) |
| `GET /members/{member_id}/purchases?unpaid_only=true` | Books they bought (paged), section 6.10 |
| `GET /members/{member_id}/reservations?open_only=true` | Their reservations (paged) |
| `GET /members/{member_id}/memberships` | All membership periods, newest first (plain list) |
| `POST /members/{member_id}/memberships` | Start/renew a membership (free) → 201. Body: `{"membership_type": "Adult"}`. Optional: `start_date` (default today), `expiration_date` (default one year later minus a day) |
| `PATCH /memberships/{membership_id}` | Change `expiration_date`, `membership_status` |

### 6.6 Staff

| Method & path | What it does |
|---|---|
| `GET /staff?status=Active` | Staff list (plain list). Use `status=Active` for a "who's at the desk" picker. |
| `GET /staff/{staff_id}` | One staff member |
| `POST /staff` | Required: `first_name`, `last_name`. Optional: `email`, `job_title`, `hire_date`, `staff_status` |
| `PATCH /staff/{staff_id}` | Change fields; set `staff_status: "Inactive"` when someone leaves (never deleted) |

`staff_id` on checkouts and returns is **optional** (leave it out for self-service).
An Inactive staff member is refused (409).

### 6.7 Loans (checkout, return, renew, lost)

A loan looks like this everywhere:

```json
{
  "loan_id": 2867,
  "copy_id": 1263, "barcode": "LIB101263",
  "book_id": 768, "title": "Shutter Island",
  "small_image_url": "https://images.gr-assets.com/books/1329269081s/21686.jpg",
  "member_id": 233, "member_name": "Jonah Okonkwo",
  "checkout_date": "2026-09-25", "due_date": "2026-10-16", "return_date": null,
  "renewal_count": 0,
  "loan_status": "Overdue",
  "days_overdue": 42,
  "checked_out_by": null, "returned_to": null
}
```

| Method & path | What it does |
|---|---|
| `GET /loans` | Loans (paged), newest first. `status`: `open` (default), `overdue` (most overdue first), `long_overdue` (90+ days overdue, most overdue first), `returned`, `lost`, `purchased`, `all`. Filters: `member_id`, `book_id`, `copy_id` |
| `GET /loans/{loan_id}` | One loan plus its `fines` (list) |
| `POST /loans` | **Check out.** See below |
| `POST /loans/{loan_id}/return` | **Check in.** See below |
| `POST /loans/{loan_id}/renew` | **Renew**: no body. Returns the loan with the new `due_date` |
| `POST /loans/{loan_id}/lost` | **Mark lost**: body optional `{"staff_id": 3}` |
| `POST /loans/{loan_id}/purchase` | **Buy a 90+ day overdue book**: section 6.10 |

#### Check out: `POST /loans`

```json
{ "member_id": 17, "barcode": "LIB100002", "staff_id": 3 }
```

Send **either** `copy_id` **or** `barcode` (a barcode scanner types the
barcode, so a desk screen will usually send that). `staff_id` is optional.
Success → **201** with the new loan (`due_date` = today + 21).

Refusals (**409**, show `detail`). The member's reasons come first, all of
them in one sentence after `"Member can't check out: "`:

- `"Member can't check out: Member status is Suspended. Current membership is Suspended."`
- `"Member can't check out: Fee balance is $39.24. Pay it down to $25.00 or less to check out."`
- `"Member can't check out: Fee balance is $24.83 ($20.00 or more), so only one book at a time. Return all 2 books already out first."`
- `"Member can't check out: \"The Dispossessed\" (LIB103718) is 120 days overdue. Return it and pay its fines, or buy it for its replacement cost ($24.99)."`
- `"Member can't check out: \"...\" came back 150 days late. Its fines must be paid first ($10.00 owed)."`
- `"Member can't check out: The purchase of \"...\" must be paid first ($24.99 still owed)."`
- `"This copy is On Loan and can't be checked out."` (or Lost / Damaged / In Repair / Sold)
- `"This copy is being held for another member's reservation."`
- `"Staff member 6 is Inactive."`

If the copy was held for **this** member, their reservation becomes
`Fulfilled` automatically.

#### Return: `POST /loans/{loan_id}/return`

Body is optional: `{"staff_id": 3}`. (`return_date` may also be sent to
backdate a return; it can't be in the future.)

```json
{
  "loan": { ... the loan, now "Returned" ... },
  "fine": { ... an Overdue fine, or null if it was on time ... },
  "hold": { ... a reservation now "Ready for Pickup", or null ... }
}
```

**Show all three to the person at the desk**, for example: "Returned. 6 days
late: $1.50 fine. ⚠ Put this copy on the hold shelf for Olivia Scott."

To return by scanning a barcode: `GET /copies?barcode=LIB100002` → use its
`current_loan_id` → `POST /loans/{current_loan_id}/return`.

Refusals: `"This loan was already returned."`, `"This loan is marked Lost."`

#### Renew: `POST /loans/{loan_id}/renew`

Refusals: `"This loan has already been renewed 2 times, the most allowed."`,
`"Another member is waiting for this book, so it can't be renewed."`, or a
borrow blocker.

#### Lost: `POST /loans/{loan_id}/lost`

Returns `{"loan": ..., "fine": ...}`. The fine is the copy's replacement cost
(`null` if the copy has no cost recorded).

### 6.8 Fines

A fine:

```json
{
  "fine_id": 526, "loan_id": 2454,
  "member_id": 300, "member_name": "Samuel Wilson",
  "book_id": 637, "title": "The Martian Chronicles",
  "fine_type": "Overdue", "fine_date": "2026-11-21",
  "amount_assessed": 10.0, "amount_paid": 3.0, "outstanding": 7.0,
  "payment_status": "Partially Paid", "payment_date": null
}
```

`payment_date` is the date of the latest payment. In the sample data only
fully `Paid` fines have one; payments you record through the API always set it.

| Method & path | What it does |
|---|---|
| `GET /fines` | Fines (paged), newest first. Filters: `status`, `unpaid_only=true`, `fine_type`, `member_id`, `loan_id` |
| `GET /fines/{fine_id}` | One fine |
| `POST /fines` | Charge a fine by hand (e.g. damage): `{"loan_id": 5120, "fine_type": "Damaged Book", "amount_assessed": 7.5}` → 201 |
| `POST /fines/{fine_id}/payments` | Record a payment: `{"amount": 1.00}`. Part payments are fine. More than `outstanding` → 409. → the updated fine |
| `POST /fines/{fine_id}/waive` | **Supervisor only.** Forgive the rest → the updated fine (`outstanding` 0). Body **required**: `{"staff_id": 2, "reason": "Book drop was broken for a week"}` |
| `POST /fines/{fine_id}/override` | **Supervisor only.** Set a new amount → the updated fine. Body: `{"staff_id": 2, "new_amount": 5.00, "reason": "..."}`. Can't go below what was already paid (no refunds). |
| `GET /fee-overrides` | The audit trail (paged): every override and every fine wiped by a purchase, with who, when, old and new amount, and the reason. Filters: `member_id`, `fine_id`, `purchase_id`, `staff_id` |

You can't pay or waive a fine that is already `Paid` or `Waived` (409).

**Overdue fines grow daily.** A book that is overdue and still out already
has an `Overdue` fine; its `amount_assessed` goes up $0.25 each day (to at
most $10.00), and paying part of it while the book is still out is allowed
(it goes back to `Partially Paid` as it grows). Its `fine_date` is the first
day the book was late. When the book is returned the fine stops growing.

**Supervisor overrides.** `staff_id` must be an **Active** staff member with
`is_supervisor: true` (sample data: 1 Margaret Okafor, 2 Daniel Reyes); a
clerk gets **409** `"Staff member 3 is not an active supervisor, so they
can't override fees."`. `reason` is required (**422** if blank). Each fine
has `overridden: true` once a supervisor has changed or waived it (or a
purchase wiped it), and it no longer grows. An override entry:

```json
{
  "override_id": 13, "fine_id": 1715, "purchase_id": null, "member_id": 233,
  "staff_id": 2, "staff_name": "Daniel Reyes", "override_date": "2026-12-05",
  "action": "Changed amount", "old_amount": 10.0, "new_amount": 5.0,
  "reason": "Book drop was broken for a week"
}
```

### 6.9 Reservations (holds)

A reservation:

```json
{
  "reservation_id": 45,
  "member_id": 78, "member_name": "Nora Thomas",
  "book_id": 1988, "title": "Zealot: The Life and Times of Jesus of Nazareth",
  "small_image_url": "https://images.gr-assets.com/books/1367929567s/17568801.jpg",
  "reservation_date": "2026-11-23",
  "expiration_date": "2026-12-03",
  "reservation_status": "Ready for Pickup",
  "notification_date": "2026-11-26",
  "held_copy_id": 3346, "held_copy_barcode": "LIB103346",
  "queue_position": null
}
```

And one still in the queue (second in line):

```json
{
  "reservation_id": 39,
  "member_id": 233, "member_name": "Jonah Okonkwo",
  "book_id": 1075, "title": "Dolores Claiborne",
  "small_image_url": "https://images.gr-assets.com/books/1394213480s/10625.jpg",
  "reservation_date": "2026-11-26", "expiration_date": null,
  "reservation_status": "Waiting", "notification_date": null,
  "held_copy_id": null, "held_copy_barcode": null,
  "queue_position": 2
}
```

`queue_position` is only set while `Waiting` (1 = next). `expiration_date` is
the last day to collect a `Ready for Pickup` hold.

| Method & path | What it does |
|---|---|
| `GET /reservations` | Reservations (paged), newest first. Filters: `status`, `open_only=true`, `member_id`, `book_id` |
| `GET /reservations/{id}` | One reservation |
| `POST /reservations` | Place a hold: `{"member_id": 17, "book_id": 1}` → 201. Comes back `Ready for Pickup` if a copy was on the shelf, otherwise `Waiting` with its `queue_position` |
| `POST /reservations/{id}/cancel` | Cancel a Waiting or Ready-for-Pickup hold. A held copy passes to the next person or back to the shelf |
| `POST /reservations/expire` | Expire holds past their pickup date (the API also does this each time it starts). Returns `{"expired": 2, "reservations": [...]}` |

Refusals (409): `"This member already has an open reservation for this book."`,
`"Member already has this book checked out."`, or a borrow blocker.

**Hold shelf list:** `GET /reservations?status=Ready for Pickup` (encode the
spaces: `status=Ready%20for%20Pickup`; `URLSearchParams` does it for you).

### 6.10 Purchases (buying a 90+ day overdue book)

When a book is **90 or more days overdue**, the member can't check out
anything else until they either return it and pay its fines, or **buy it**
at the copy's replacement cost. Buying closes the loan (`loan_status`
`Purchased`), marks the copy `Sold`, and records a purchase. Until the
purchase is paid, its price counts in the member's `balance_due` and blocks
checkout.

A purchase:

```json
{
  "purchase_id": 13, "loan_id": 7594,
  "member_id": 114, "member_name": "Jonah Roberts",
  "copy_id": 3718, "barcode": "LIB103718",
  "book_id": 2210, "title": "The Dispossessed",
  "purchase_date": "2026-12-05",
  "price": 24.99, "amount_paid": 0.0, "outstanding": 24.99,
  "payment_status": "Unpaid", "payment_date": null,
  "sold_by": 3
}
```

| Method & path | What it does |
|---|---|
| `POST /loans/{loan_id}/purchase` | Buy the book → **201** `{"loan": ..., "purchase": ...}`. Body optional: `{"staff_id": 3, "pay_now": 24.99}` (`pay_now` records a payment at the same time). **409** if the book is less than 90 days overdue, the loan is already closed, or the copy has no replacement cost. |
| `GET /purchases` | Purchases (paged), newest first. Filters: `status`, `unpaid_only=true`, `member_id` |
| `GET /purchases/{purchase_id}` | One purchase |
| `POST /purchases/{purchase_id}/payments` | Record a payment: `{"amount": 10.00}`. Part payments are fine; more than `outstanding` → 409. → the updated purchase |
| `GET /members/{member_id}/purchases` | One member's purchases |

Find the books that qualify with `GET /loans?status=long_overdue` (or
`?member_id=...&status=long_overdue`).

## 7. Screens to build

You don't have to build all of these. **A strong minimum is 1, 2, 3, 4 and
5**; the rest show off the full ERD. Endpoints are in brackets.

### 1. Catalog / search (the home page)
- Search box → `GET /books?q=...` (search as the user types, with a short
  delay, or on Enter).
- Filters: category dropdown (`GET /categories`), language, "available now"
  checkbox, sort dropdown.
- Show results as cards or rows: cover (`small_image_url`), title, authors,
  year, rating (stars from `average_rating`), "2 of 3 available".
- Pagination using `total` / `pages`.

### 2. Book detail
- `GET /books/{id}`: big cover (`image_url`), title, authors (each a link to
  the author page), category, publisher, ISBN, rating, publication year.
- Copies table: barcode, shelf, condition, status badge.
- "N people waiting" from `waiting_reservations`.
- Buttons: **Reserve for a member** (pick member → `POST /reservations`),
  **Add copy** (`POST /books/{id}/copies`), **Edit** (`PATCH /books/{id}`).

### 3. Members list and member account
- List + search: `GET /members?q=`.
- Account page: `GET /members/{id}` for the header (status, membership,
  **can_borrow / borrow_blockers**, **balance due** and **checkout_rule**,
  e.g. a badge "No limit" / "One book at a time" / "Blocked: owes over $25"),
  then tabs:
  - Current loans `GET /members/{id}/loans?status=open` with **Renew** and
    **Return** buttons on each row. A loan 90+ days overdue (`days_overdue` ≥
    90) is highlighted and gets a **Buy this book** button →
    `POST /loans/{loan_id}/purchase` (show its price first: the copy's
    `replacement_cost` from `GET /copies/{copy_id}`).
  - History `GET /members/{id}/loans?status=all`
  - Fines `GET /members/{id}/fines` with **Pay**, and for supervisors
    **Waive** / **Change amount** (pick the supervisor, type a reason).
  - Purchases `GET /members/{id}/purchases` with **Pay**
    (`POST /purchases/{id}/payments`).
  - Reservations `GET /members/{id}/reservations` with **Cancel**.
  - Memberships `GET /members/{id}/memberships` with **Renew membership**.
- **New member** form → `POST /members` (include a membership type dropdown).
- **Edit / suspend** → `PATCH /members/{id}`.

### 4. Circulation desk: checkout
1. Find the member (search box → `GET /members?q=`, or type a member number).
2. Show their `GET /members/{id}` summary: balance due and `checkout_rule`.
   If `can_borrow` is false, show **every** blocker in red and **disable**
   checkout (a hard stop: there is no override). Refresh this summary after
   every checkout, return or payment, because it can change.
3. Optional "staff at desk" picker (`GET /staff?status=Active`), remembered
   between checkouts.
4. Barcode box: on Enter → `POST /loans` with `member_id` + `barcode`.
5. On 201, add the loan to a "checked out this visit" list with its due date
   and clear the box for the next barcode. On 409, show `detail`.

### 5. Circulation desk: return
1. Barcode box → `GET /copies?barcode=...` → take `items[0].current_loan_id`.
   If there's no copy, show "Unknown barcode"; if `current_loan_id` is null,
   show "This copy isn't checked out".
2. `POST /loans/{loan_id}/return`.
3. Show the result: title, member, on time or late, the **fine** if any, and
   a very visible **"Hold for <name>"** alert if `hold` is not null.

### 6. Overdue list
`GET /loans?status=overdue`: member, title, due date, `days_overdue`, with
links to the member page. (Most overdue first.) Highlight loans 90+ days
overdue (or offer a "90+ days" filter: `GET /loans?status=long_overdue`),
each with a **Buy this book** button (`POST /loans/{loan_id}/purchase`).

### 7. Fines
`GET /fines?unpaid_only=true`: who owes what (overdue fines grow daily, so
reload rather than caching). A **Pay** button on each. **Supervisor
override**: **Waive** and **Change amount** buttons open a small form: pick
the supervisor from `GET /staff?status=Active` where `is_supervisor` is true,
type the reason (required), then `POST /fines/{id}/waive` or
`POST /fines/{id}/override`. Show a "Changed by a supervisor" badge when
`overridden` is true, and an **Override history** list from
`GET /fee-overrides`. Optional "charge damage fine" form → `POST /fines`.
Also list unpaid book purchases (`GET /purchases?unpaid_only=true`) with
**Pay** (`POST /purchases/{id}/payments`) and, for supervisors, **Change
price** (`POST /purchases/{id}/override`).

### 8. Reservations / hold shelf
- Hold shelf: `GET /reservations?status=Ready for Pickup` (barcode, member,
  last pickup day).
- Queue: `GET /reservations?status=Waiting`.
- Button: **Expire old holds** → `POST /reservations/expire`.

### 9. Dashboard
`GET /stats` as tiles (books, copies on loan, overdue, unpaid fines total,
holds waiting) with links to screens 6-8.

### 10. Admin: authors, categories, publishers, staff
Simple list + add/edit forms for each: `/authors`, `/categories`,
`/publishers`, `/staff`. Also **Add book** (`POST /books`): authors picker
(search `GET /authors?q=`), category and publisher dropdowns.

## 8. Example code

Plain JavaScript (works in React, Vue, Svelte, or a plain page). One helper
handles the base URL, JSON, and both error formats.

```js
// api.js
const API = import.meta.env?.VITE_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(status, detail) {
    // detail is a string (409/404/422 from our rules) or a list (422 from FastAPI's checks)
    const message = Array.isArray(detail)
      ? detail.map(d => `${d.loc.filter(p => p !== "body" && p !== "query").join(".")}: ${d.msg}`).join("; ")
      : detail;
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

export async function api(path, { method = "GET", body, params } = {}) {
  const url = new URL(path, API);
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, v);
    }
  }
  const res = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, data?.detail ?? res.statusText);
  return data;
}
```

Using it:

```js
import { api, ApiError } from "./api.js";

// Search the catalog, page 1
const page = await api("/books", { params: { q: "harry potter", available: true, page: 1, page_size: 20 } });
console.log(`${page.total} books`, page.items);

// Check out by barcode
try {
  const loan = await api("/loans", { method: "POST", body: { member_id: 17, barcode: "LIB100002" } });
  showSuccess(`Due ${loan.due_date}`);
} catch (e) {
  if (e instanceof ApiError && e.status === 409) showWarning(e.message);   // a library rule said no
  else showError(e.message);
}

// Return by barcode
const found = await api("/copies", { params: { barcode: "LIB100002" } });
const copy = found.items[0];
if (!copy) showWarning("Unknown barcode");
else if (!copy.current_loan_id) showWarning("This copy isn't checked out");
else {
  const { loan, fine, hold } = await api(`/loans/${copy.current_loan_id}/return`, { method: "POST" });
  if (fine) showWarning(`Late: $${fine.amount_assessed.toFixed(2)} fine`);
  if (hold) showAlert(`Put on hold shelf for ${hold.member_name}`);
}
```

Formatting helpers:

```js
const money = n => `$${n.toFixed(2)}`;
// Dates are "YYYY-MM-DD". Add T00:00 so the browser doesn't shift it a day for time zones.
const niceDate = s => s && new Date(`${s}T00:00`).toLocaleDateString();
```

## 9. Finding good test data

The sample data comes from the CSV files in `data/sample/` (one per table;
see `data/sample/README.md`), so **everyone has the same ids, names and
barcodes** after a fresh start or a reset. Only the dates move: they are
shifted to the day the data is loaded, so there are always loans out and some
overdue. `FRONTEND_GUIDE.md` section 7 lists concrete examples (a suspended
member, a member with 5 books out, an overdue barcode...).

Don't hard-code ids in the frontend itself; find records through the API.
Useful requests:

| I need... | Request |
|---|---|
| A member who can borrow | `GET /members?status=Active`, then open one and check `can_borrow` |
| A suspended member (checkout refused) | `GET /members?status=Suspended` |
| A member whose membership lapsed | `GET /members?status=Expired` |
| A copy on the shelf | `GET /copies?status=Available` |
| A copy someone has | `GET /copies?status=On Loan` |
| Overdue loans | `GET /loans?status=overdue` |
| A book with a queue | `GET /reservations?status=Waiting` (use its `book_id`) |
| A hold waiting on the shelf | `GET /reservations?status=Ready for Pickup` |
| Unpaid fines | `GET /fines?unpaid_only=true` |
| Books 90+ days overdue (can be bought) | `GET /loans?status=long_overdue` |
| Unpaid book purchases | `GET /purchases?unpaid_only=true` |
| Members owing $20 or more | open members and check `checkout_rule` (examples in `FRONTEND_GUIDE.md` section 7) |
| Popular books with covers | `GET /books` (default sort is most-rated first) |

Made a mess while testing? Reset everything:
`docker compose exec api python -m app.seed --reset`.

## 10. Gotchas

- **Titles include the series**: "The Hunger Games (The Hunger Games, #1)".
  That's how Goodreads stores them; show them as they are (or style the part
  in parentheses smaller).
- **Cover images** are links to Goodreads' servers. Some books have a
  "no photo" placeholder image, and a link could stop working. Give every
  `<img>` a fallback (an `onerror` that swaps in a plain book icon) and
  `alt={title}`.
- **Book vs copy**: you reserve a *book*, but you check out and return a
  *copy*. The desk screens work with barcodes (copies); the catalog works
  with books.
- **The checkout limits are hard stops.** Never add an "override" or
  "check out anyway" button: the backend refuses, whatever the screen does.
  Disable checkout when `can_borrow` is false and show `borrow_blockers`.
- **A purchased book is gone**: its copy is `Sold` and its loan `Purchased`;
  it can't be returned or checked out again.
- **`Overdue` is calculated**: a loan becomes `Overdue` the day after its due
  date without anything being saved. Reload data rather than caching it all
  day.
- **"Today" is the library's date** (`GET /rules` → `today`), in the
  America/Denver time zone. Use it, not the browser's clock, for "due in N
  days".
- **Fines update daily**: a book still out and overdue already has an
  `Overdue` fine that grows each day and counts toward the $20 / $25 fee
  limits, so a member's `balance_due` and `checkout_rule` can change from one
  day to the next. Reload them rather than keeping them all day.
- **No membership fees**: membership is free; there are no fee fields on
  memberships.
- **Every title and author name is in English letters.** books.csv has 76
  titles and 73 author names in other alphabets (Arabic, Persian, Japanese,
  Korean, Greek, Hebrew, Russian). The backend replaces them with English
  versions from `data/english_names.csv`: a known English title or a
  translation for titles, the usual English spelling for names. When a book
  already listed the same person in English (e.g. "Kyung-Sook Shin, 신경숙"),
  they are one author. `language` still says the book's original language
  (e.g. `ara`). Accented letters (é, ü, ō) are kept.
- **Some books have no ISBN** (703 of them, because the data was damaged in
  the original file), and some have `publication_year: null` (very old
  works).
- **Language codes are messy** in the source data: `eng` (6,341 books),
  `en-US` (2,070), `en-GB` (257) and `en-CA` (58) all mean English; a few
  dozen are `spa`, `fre`, `ger` and others. If you build a language filter,
  you may want to group the English ones.
- **Many covers are a "no photo" placeholder** (URLs containing `nophoto`).
  You may want to show your own placeholder instead when you see one.
- **Encode query values**: `Ready for Pickup` has spaces; `URLSearchParams`
  (used in the helper above) does this for you.
- **Don't send `null` for required fields in PATCH**: to "clear" an optional
  field (e.g. `email`), sending `null` is fine; for required ones (a title, a
  name, a status) you'll get a 409/422.

## 11. Notes for Claude Code

The person you are working with is building this frontend for a class and
**does not have a computer science background**. They will paste the prompts
from `FRONTEND_GUIDE.md`, `STEPS_PERSON_A.md` or `STEPS_PERSON_B.md`. Their
project folder should contain a copy of `frontend-starter/CLAUDE.md`, whose
rules repeat the most important points below. Please:

- **Never change anything in the backend folder.** If the API seems wrong or
  is missing something, explain the problem in plain words so they can pass
  it to the backend owner.
- Build **one screen at a time**, then start the frontend dev server and give
  them the exact link to open, plus what to click to check it works.
- Use the `api()` helper from section 8 and keep the API address
  (`http://localhost:8000`) in one config value.
- Show the API's `detail` messages to the user as they are; they are written
  for people. Never recalculate due dates, fines or availability in the
  frontend.
- After each screen works, make a Git commit in the frontend folder, so they
  can go back to a working version.
- Explain what you did in short, plain sentences, without jargon (or define
  it). Assume they don't know what a component, a port or a terminal is.
- If something needs them to act (install a program, open Docker Desktop),
  say exactly what to click.
- **Two people may share this frontend** (see `STEPS_PERSON_A.md` and
  `STEPS_PERSON_B.md`). Person A owns the shared files (menu and routing,
  `api()` helper, styles) and `frontend/src/pages/browse/` (screens 1, 2, 9,
  10); Person B owns `frontend/src/pages/desk/` (screens 3-8). Only change
  files in the folder of the person you are working with; if you don't know
  which person that is, ask. Pull before starting work and push after each
  working screen. If a shared file needs changing for Person B, explain what
  and why so they can ask Person A.

## 12. When the backend changes

The backend owner will tell you when an endpoint changes and add a line to
the **Change log** at the end of `README.md`. Then:

```bash
git pull
docker compose up -d --build
```

If something you need is missing (a filter, a field, a new endpoint), ask
the backend owner rather than working around it in the frontend.
