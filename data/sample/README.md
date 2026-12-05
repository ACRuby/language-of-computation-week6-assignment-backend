# The fake library data

These files are the made-up data the backend loads the first time it starts
(and again whenever someone runs the reset command). Everyone on the team
gets exactly this data, so the same member numbers and barcodes work on
every computer.

**Open any file in Excel, Numbers or Google Sheets to look around.** Editing
them doesn't change a running app: the app works from its database. (The
backend owner can change them on purpose; see the end of this page.)

Everything here is invented: the people, addresses (`555-01xx` phone numbers,
`@example.com` emails), loans and fines. The publisher and category given to
each book are also made up, because the real book list (`../books.csv`, 10,000
books from Goodreads) doesn't include them. Some genres will look wrong.

## The files

| File | One row is... | Rows |
|---|---|---|
| `staff.csv` | A library employee (`staff_status` Active or Inactive; `is_supervisor` True for the 2 who may override fees) | 6 |
| `members.csv` | A library member (`member_status`: Active, Suspended, Expired or Inactive) | 300 |
| `memberships.csv` | One yearly membership (free: a public library) | 711 |
| `categories.csv` | A genre, e.g. Fantasy | 10 |
| `publishers.csv` | A publishing company | 10 |
| `book_details.csv` | The made-up category, publisher and "date added" of one book | 10,000 |
| `book_copies.csv` | One physical copy with its barcode, shelf, `copy_status` (Available, On Loan, Reserved, Lost, Damaged, In Repair, Sold) and `replacement_cost`: the book's made-up price, the same for every copy of a book ($7.99-$29.99, like real paperback and hardcover prices) | 16,782 |
| `loans.csv` | One checkout of one copy by one member (with return date if it came back) | 7,607 |
| `fines.csv` | A charge on a loan (overdue, lost, damaged) and how much is paid. Fines for overdue books still out aren't in the file: the backend creates them when it loads the data, and they grow daily | 1,703 |
| `reservations.csv` | A member's place in the queue for a book | 109 |
| `purchases.csv` | A book a member bought after keeping it 90+ days overdue, at the book's price, and how much is paid | 12 |
| `fee_overrides.csv` | The record of each fee changed: here, the 12 overdue fines wiped because the book was bought | 12 |
| `generated.json` | The date the data was made "as of", and the random seed | |

Columns ending in `_id` point to a row in another file: `member_id` 58 in
`loans.csv` is the member on row 58 of `members.csv`; `book_id` 1 is book 1 in
`../books.csv` (*The Hunger Games*). To make the files readable, some have
extra columns at the end, such as `title` or `member_name`; the backend
ignores those.

## Dates

The data was made as of the date in `generated.json`. When the backend
loads it, **every date is moved forward by the days since then**. A loan due
"3 days before" that date is due 3 days before the day you load it, so the
data never goes stale.

## For the backend owner: making the files again

```bash
python -m app.sample_data                # new files as of today, same seed
python -m app.sample_data --seed 7       # different made-up people and loans
```

Then reset the database (`docker compose exec api python -m app.seed --reset`
after rebuilding), run the tests, and tell the frontend team: the member
numbers and barcodes in `FRONTEND_GUIDE.md` section 7 and the checklists in
`STEPS_PERSON_A.md` and `STEPS_PERSON_B.md` must be updated to match.
