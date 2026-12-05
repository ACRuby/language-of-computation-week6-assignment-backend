# Limitations of our application

What this library app does **not** do, or has not been tested for. These
would need to be addressed before using it in a real library (a production
environment).

## 1. Barcode scanning has not been tested with a real scanner

The checkout and return desks work by typing a copy's barcode (like
`LIB100002`). We assume a barcode scanner would work, because most USB
scanners act like a keyboard: they "type" the barcode and press Enter. But
**we do not have a physical barcode scanning device, so this is untested.**
Before going live, test with the actual scanner model: that it types the
full barcode, that it sends Enter (or what it sends instead), that the
barcode box has the cursor when staff scan, and that printed labels in the
`LIB` + number format scan correctly.

## 2. No logins or staff permissions

Anyone who can open the app can do anything: check out, edit books, sell a
book. Staff are recorded on checkouts and returns, but nobody signs in to
prove who they are.

Fee overrides are limited to **supervisors** (staff marked `is_supervisor`)
and need a written reason, and every override is recorded. But because
nobody signs in, the app only checks that the **staff number** typed belongs
to a supervisor: anyone who knows a supervisor's number could use it. A real
library needs staff accounts with passwords, so an override is tied to the
supervisor who is actually signed in.

The lending rules (fee limits, one book at a time, the 90-day rule) **are**
enforced by the backend for every request, so a screen can't get around
them. But without logins, anyone could still call the backend directly (for
example from its `/docs` page).

## 3. Payments are recorded, not taken

Paying a fine or buying a book only records that money was paid. The app
does not take card payments or connect to a till; staff take the money
separately.

## 4. Nobody is actually notified

When a reserved book is ready, the reservation records a "notification
date", but no email or text message is sent.

## 5. It runs on one computer, with practice data

- The backend runs on each person's own laptop (`localhost`), not on a
  server. Each person has their own copy of the data.
- The members, staff, copies, loans and fines are made up. The publishers and
  genres given to books are made up too (some will look wrong), because the
  book list doesn't include them.
- 76 titles and 73 author names were in other alphabets and are shown in
  English. Where no published English title was known, the title is a
  translation made with Claude and has not been checked by a translator
  (`data/english_names.csv` says which).
- Sample dates are moved to the day the data is loaded, so the data drifts
  (more loans become overdue, fines grow) until it is reset.
- **Book prices are made up.** Each book has one price (all its copies the
  same), shaped like real US prices: mass-market paperback $7.99-$9.99, trade
  paperback $12.99-$18.99, hardcover $22.99-$29.99, children's books
  $6.99-$12.99. The format is a random guess, not the book's real format or
  price. Real prices from Amazon would need Amazon's Product Advertising API,
  which requires an approved Amazon Associates account; scraping Amazon's
  website is against its terms. The 12 past purchases in the sample data are
  made up too.

## 6. Fines and fees: simplifications

- Overdue fines ($0.25 a day, at most $10) are updated daily. They are
  recalculated whenever fines or balances are looked at, not by a scheduled
  job, so the database only changes when someone uses the app; what people
  see is always current.
- The 90-day rule blocks checkout until the book is returned and its fines
  paid, or bought at its replacement cost (which wipes its fines). A copy
  with no replacement cost recorded can't be sold.
- There are no refunds, and no way to undo a purchase, a payment or an
  override. A supervisor can lower a fee, but never below what was already
  paid.
- "Today" is the date in one time zone (America/Denver) for everyone.

## 7. Setup problems we have seen

- Docker Desktop is required on every computer that runs the backend.
- Antivirus software that scans secure (HTTPS) connections, such as Norton
  360, can stop the backend from being built (a `CERTIFICATE_VERIFY_FAILED`
  error). See the troubleshooting table in [README.md](README.md).

## 8. Not tested

- Many people using one shared backend at the same time.
- Screen readers and other accessibility needs (that depends on the frontend).
- Phones and tablets (that depends on the frontend).
