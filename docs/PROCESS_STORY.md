# Building the Library Backend: The Story of Our Process

27 November 2026 · Abigail

> This is a copy of the shared document written as source material for a
> paper about how the backend was built. Its diagrams are in
> [`docs/images/`](images/).

## About this document

This is the story of how the backend for our team's library application was built, written as source material for a paper about the process. Abigail built it working with Claude Code (an AI coding assistant): first in one working session on 27 November 2026, then in rounds of changes up to 5 December, the last ones during a live working session with the frontend team.

It covers what was asked, what was reused from earlier weeks, the decisions made and who made them, the problems hit and how they were solved, and how the work was handed to the frontend team. Everything here is taken from the session itself; nothing is reconstructed from memory.

- **Code:** [github.com/ACRuby/language-of-computation-week6-assignment-backend](https://github.com/ACRuby/language-of-computation-week6-assignment-backend)
- **Instructions for the frontend team:** [`FRONTEND_GUIDE.md`](../FRONTEND_GUIDE.md) in that repository
- **How to run it:** [`README.md`](../README.md) in that repository

## The assignment

Week 6 asked each team to split one application into two separately built parts that talk only through an API: one student owns the backend, the others own the frontend.

The course's reasoning: in a *monolith*, everyone works in one application and has to understand all of it, from the database to the screen. Separating the backend from the frontend lets different people build them at the same time, on different computers.

The backend owner had to:

1. Create a public GitHub repository named `language-of-computation-week6-assignment-backend`.
2. Build a Python application with **FastAPI**, backed by a **PostgreSQL** database running in **Docker** through a `docker-compose.yml` file.
3. Use the `books.csv` file from Modules 3 and 4 (the goodbooks-10k dataset: 10,000 popular books from Goodreads).
4. Write a `README.md` precise enough that the teammates' Claude could run the backend on their own Mac or Windows computers.
5. Push it and send the link, and tell teammates whenever an endpoint changes.

Abigail added two deliverables beyond the assignment: very detailed instructions for the classmate building the frontend, and this process story for the classmate writing the paper.

## Where we started: reusing earlier weeks

The backend was built on four weeks of earlier work rather than from scratch. The first step was finding it: Claude searched the computer and found the class folders under `workspace/language-of-computation/`.

| Week | What it held | How week 6 used it |
| --- | --- | --- |
| 2 | A 12-table library ERD (SQLite): books, copies, authors, members, memberships, staff, loans, fines, reservations, publishers, categories. Loader scripts for books, made-up publishers/genres, and sample people and loans. | The database design, almost unchanged. The loader logic (splitting author names, guessing genres from keywords, generating loans) was carried over. |
| 3 | A two-table cleaning ERD (`books` + `warnings`) agreed with teammates, and the rules for repairing damaged ISBNs. | Not used as the database: it describes a data-cleaning pipeline, not a library. Its rules live on through week 4's code. |
| 4 | `isbn.py`, which checks and repairs ISBNs (e.g. an ISBN-13 stored as `9.78043902348e+12` after passing through a spreadsheet), and the same `books.csv`. | Copied in unchanged to clean every book's ISBN on load. |

There were two ERDs to choose from. The week 2 one was chosen because it models a library; the week 3 one models data cleaning. The `books.csv` downloaded from the assignment's link was checked byte for byte (SHA-256 hash) against the week 4 copy and was identical, so the earlier cleaning work applied without changes.

## Decisions made before any code

Before writing code, Claude stopped and asked Abigail two questions whose answers would change what got built. Everything else used a sensible default, stated openly.

| Question | Options offered | Abigail chose | What it meant |
| --- | --- | --- | --- |
| How much of the week 2 ERD to build? | Core 6 tables (Claude's recommendation); core 6 + fines + reservations; all 12 | **All 12 tables** | The full library: memberships, staff, fines and reservations too. Publishers and categories had to be invented again, because `books.csv` doesn't contain them. |
| Where do the two write-ups go? | Guide in the repo + story as a shareable doc (recommended); both in the repo; both as Word files | **Guide in the repo, story as a doc** | The frontend guide sits next to the code, where the teammates' Claude can read it; this story is a separate document to send. (Later, a copy of the story was also added to the repository.) |

Claude recommended the smaller scope because it was less for the frontend team to cover. Abigail chose the larger one, and the backend was built to match.

The lending rules came from Abigail's own week 2 sample-data script rather than new guesses: 21-day loans, at most 5 books out per member, $0.25 a day overdue fines capped at $10, 7 days to collect a hold, and the yearly membership fees. A few rules had no earlier source, so Claude chose them and flagged them for Abigail to review:

- at most **2 renewals** per loan (the week 2 data contained up to 2, but no rule was written down);
- a loan **can't be renewed while someone else is waiting** for the book;
- **unpaid fines do not block** borrowing (no rule existed either way).

One more default: "today" (for due dates and fines) uses the America/Denver time zone, matching the laptop the backend was built on.

## Designing the database: SQLite to PostgreSQL

The week 2 design moved to PostgreSQL almost intact: the same 12 tables, relationships and rules. The changes were either forced by the new database or needed by the new frontend.

| Change | Reason |
| --- | --- |
| Names became `snake_case` (`book_id`, not `BookID`) | PostgreSQL silently lower-cases unquoted names, so `BookID` would become `bookid`. The same names then flow straight into the JSON the frontend sees. |
| Real `DATE` and exact-money `NUMERIC(10,2)` types | In week 2, SQLite stored dates as text, and a custom check to reject "30 February" had needed a fix for older SQLite versions. PostgreSQL refuses impossible dates by itself. |
| Six columns added to `books`: ISBN-13, Goodreads id, average rating, ratings count, two cover-image links | They are in `books.csv`, and a catalog screen needs covers and ratings to be worth looking at. |
| New `reservations.held_copy_id` | Week 2 marked a copy "Reserved" but never recorded *which* member it was held for, so nobody could tell if the person at the desk was the right one. |
| A lost loan no longer blocks its copy forever | Under the old "one open loan per copy" rule, a lost book that was later found could never be lent again. |
| "Overdue" is never stored, always calculated | A stored "Overdue" goes stale the day after it is saved. Week 2 had already suggested this in its overdue view; now it applies everywhere. |

The week 2 *triggers* (small programs inside the database that run automatically) were rewritten in PostgreSQL's language. They keep each copy's status in step with its loans: refuse to lend an unavailable copy, mark it On Loan at checkout, put it back to Available on return.

This gives two layers of protection. The API checks every rule first, so it can explain a refusal in plain words. The database enforces the same rules again, as a last line of defence against bugs.

## Building the API

The API is a set of web addresses (*endpoints*) that the frontend calls to read and change data. It has 62 routes across ten areas: overview, books and copies, authors, publishers, categories, members, memberships, staff, loans, fines, and reservations.

![The frontend talks only to the API; the API alone talks to the database. Frontend (built by teammates, runs in the browser) connects by HTTP + JSON to the Library API (FastAPI, port 8000), which connects by SQL to PostgreSQL 17. A loader fills the empty database on first start. The API and database run together under Docker Compose.](images/architecture.png)

The frontend team never touches the database: every read and change goes through the API, which checks the library's rules first.

Four design choices shaped it, each made with the frontend team in mind:

1. **The rules live in one file.** Checkout, return, renew, lost book, holds and payments are all in `circulation.py`, apart from the endpoints. Several actions share rules (a return can hand the copy to the next person waiting; so can cancelling a hold), and one place is easiest to read and check.
2. **Every refusal is a sentence a person can read.** A blocked checkout answers, for example, "Member already has 5 books out, the most allowed." The frontend can show it as-is instead of decoding error codes. Database errors are translated too: a duplicate barcode becomes "Another copy already has this barcode."
3. **Answers are shaped for screens.** A member's record includes `can_borrow` and a list of reasons why not, so a screen can warn *before* a checkout is tried. A loan includes the book title and member name, so a list doesn't need extra requests.
4. **Each action is all-or-nothing.** Every request runs as one database *transaction*: if any step fails, everything it did is undone, so a checkout can never half-happen. The copy being lent is locked while it is processed, so two desks can't lend the same copy at once.

FastAPI generates interactive documentation from the code at `/docs`, where the frontend team can try every endpoint in the browser. The API also allows calls from any web address (*CORS*); without that, a browser would block a frontend on one port from reading answers from the API on another.

## Loading the books and sample data

The first time the backend starts, it fills an empty database in about 7 seconds: all 10,000 books, plus made-up sample data so the frontend has something realistic to show.

- **Real data from `books.csv`:** titles, authors (split into first and last names with the week 2 rules, so "Ursula K. Le Guin" becomes *Ursula K.* + *Le Guin*), ratings and cover images. ISBNs were repaired with the week 4 code. Exactly **703 books** were left with no usable ISBN, the same 703 the week 4 run had flagged, which confirmed the old rules carried over intact.
- **Invented data:** 10 categories and 10 publishers assigned to books (keyword guesses, so some look wrong), 6 staff, 300 members with membership history, 1 to 3 copies of every book, about 18 months of loans for the 2,000 most popular titles, fines and reservations. Week 2 had 300 books and 40 members; the numbers were scaled up because all 10,000 books are loaded now.

The sample data is generated from a fixed random *seed*, so every teammate's computer gets the same people and loans (in round two this data moved into CSV files). Dates are relative to the day it loads, so there are always loans out and some overdue. Teammates can put it back to the start at any time with one command.

**A design change made for safety.** The first version loaded everything with the database's automatic checks switched off, to avoid a clash with the triggers. Before testing, Claude noticed this also switched off the checks that every loan points to a real member and a real copy, so a bug in the generator could have slipped through unnoticed. The loader was rewritten so all checks stay on. Copies go in as Available, the loans' own triggers mark them On Loan exactly as a real checkout would, and only then do copies get their final status (Lost, Damaged, Reserved).

## The obstacle: Docker wasn't there

The biggest delay wasn't code: the database couldn't run because Docker wasn't installed. Claude found this at the very start, while checking the tools, and asked Abigail to install Docker Desktop while the code was being written.

Work carried on in parallel. Everything that didn't need a database was checked meanwhile: all 62 routes loaded, and the sample-data generator ran in memory in under 3 seconds with sensible counts.

When the code was done, Docker still wasn't on the computer, and Abigail reported seeing nothing related to it. Claude looked closer and found three things:

- The Docker installer **had** been downloaded, twice (19 and 24 November), but never run.
- Both copies carried a valid digital signature from Docker Inc, so they were safe to run.
- **WSL** (Windows Subsystem for Linux), which Docker needs on Windows to run Linux programs like PostgreSQL, wasn't installed either.

Installing software needs administrator approval and acceptance of Docker's license, which are the user's to give, not the assistant's. So Claude wrote step-by-step instructions instead: turn on WSL with one command in an administrator PowerShell, restart, run the newer installer, start Docker Desktop and wait for "Engine running". Abigail followed them, and the work resumed.

One small snag followed: the terminal Claude was using had been opened before Docker was installed, so it couldn't find the `docker` command until its settings were reloaded. Teammates may meet the same thing, so the README tells them to open a new terminal after installing.

## Testing, and what it found

All **28 automated tests passed on the first run** against the real PostgreSQL database. They had been written before Docker was available, so this was their first contact with a database.

The tests run in their own database (`library_test`), so they never touch the data teammates see, and they "freeze" today's date so due dates and fines are predictable. A test can move the clock forward, for example to check that a book returned 6 days late is fined $1.50 and one returned 106 days late is capped at $10.00.

| Test file | What it checks |
| --- | --- |
| `test_catalog.py` (9 tests) | Books, copies, authors, categories, publishers: ISBN checking, search, paging, friendly duplicate errors, what can and can't be deleted |
| `test_circulation.py` (17 tests) | Every lending rule: who can borrow, the 5-book limit, due dates, fines and their cap, renewals, lost books, payments and waivers, the reservation queue, holds expiring, memberships lapsing |
| `test_seed.py` (2 tests at first; 4 after round two) | Loading all 10,000 books, then checking the sample data obeys every rule (e.g. a copy is On Loan exactly when it has an open loan) |

Passing tests weren't treated as the end. The full system was then started in Docker, as teammates would run it, and used over real web requests, the way a frontend would.

**Testing found a speed problem.** The first page of the book list took about 330 milliseconds. The cause: to show 20 books, the query worked out authors and copy counts for all 10,000 books first. It was fixed in two steps:

1. Count the matching books without that extra work: about 160 to 200 ms.
2. Pick the page's 20 books first, then add their details: **about 15 to 50 ms**, roughly ten times faster than at the start.

All 28 tests were re-run after each change. The real responses from this run were also copied into the frontend guide, replacing the illustrative examples written earlier, so the guide shows exactly what the API returns.

## Publishing and handing over

The code went public only after Abigail explicitly approved it. Claude asked first because a public repository can be seen by anyone, and confirmed nothing secret was included: the only password is the local-only database password, which nothing outside the computer can reach.

Two checks happened before and after publishing:

- **Line endings.** Windows and Mac mark the end of a line differently, and Git warned it would convert them. A `.gitattributes` file now makes every computer get identical files.
- **The teammate test.** After pushing, Claude cloned the repository fresh from GitHub into an empty folder and started it with the one command from the README, exactly as a teammate would. It was ready in 10 seconds with all 10,000 books loaded. That test copy was then removed.

The handover consisted of three documents in the repository (the frontend guide was later rewritten; see round two):

| Document | Reader | What it holds |
| --- | --- | --- |
| `README.md` | Teammates and their Claude | Installing Docker on Mac or Windows, starting the backend with one command, checking it works, everyday commands (update, stop, reset data), and fixes for common problems |
| `FRONTEND_GUIDE.md` (first version) | The frontend classmate and their Claude | The conventions (JSON, dates, money, paging, the two error formats), every status value and its meaning, the lending rules, every endpoint with real examples, ten suggested screens with the calls each uses, starter JavaScript, test-data recipes, pitfalls, and a ready-made prompt for Claude Code |
| `docs/erd.md` | Anyone curious about the database | The ERD as a diagram and what changed since week 2 |

The README also has a change log. Following the assignment's hint, whenever an endpoint changes, the backend owner adds a line there and tells the team to run `git pull` and rebuild.

## Round two: a fake data file and a guide for a non-programmer

After the first release, Abigail asked for two more things: a fake data file of employees, members, book status and so on, and frontend instructions that are "super easy to follow", because the classmate building the frontend has no computer science background.

**Fake data as files.** Until then, the backend invented its fake data in code each time it started. Claude asked whether the new file should feed the backend or just be a copy to look at, and in which format. Abigail answered with the second request instead, so Claude went with its stated recommendation: one CSV file per table in `data/sample/` (staff, members, memberships, copies, loans, fines, reservations, plus each book's made-up category and publisher), and the backend loads from them.

Three details made the files work for people as well as code:

- **Readable extra columns.** A loan row also shows the book title and member name, so the file makes sense in Excel. The loader ignores these columns.
- **Dates that never go stale.** The files record the date they were made; on loading, every date moves forward by the days since then, so there are always loans due and some overdue.
- **A guard against hand edits.** A test regenerates the files and checks they match byte for byte, so the files and the code that makes them can't silently drift apart.

Abigail then checked that the books still came from the original `books.csv` and that the fake data only filled the tables that file has no data for. Claude confirmed it against the running database: all 10,000 books matched the file exactly. The one invented fact about each book, its genre and publisher, was explained, and Abigail chose to keep it so the catalog can be filtered by genre.

**A guide for someone who doesn't code.** The original guide was a technical reference: accurate, but written for programmers. It was split in two. `API_REFERENCE.md` keeps the technical detail and is addressed to the classmate's Claude, with notes asking it to explain in plain words, build one screen at a time, and never touch the backend. The new `FRONTEND_GUIDE.md` is for the classmate:

- a restaurant analogy (database = pantry, backend = kitchen, frontend = dining room);
- a glossary of the words they will meet (localhost, port, clone, commit, book vs copy);
- a setup checklist, ending with a prompt that asks Claude to check what is missing;
- seven copy-paste prompts, one screen each, each followed by a "Check it" list;
- a troubleshooting table: what you see, and what to do.

The file-based data made the guide concrete. Because everyone now gets the same data, it can say "member 259, Dorothy Allen, is suspended: checking out to her must be refused" instead of "find a suspended member". To make sure those promises hold, Claude wrote a test that replays the guide's walkthrough step by step against freshly loaded data, on a different date from the one the files were made for. It passed, as did all 31 tests, and a fresh clone from GitHub loaded the files and showed the same examples.

## Round three: names in other alphabets

On 5 December, Abigail noticed a book in the CSV with Korean characters next to an English name and suspected it was counted twice. Claude checked before changing anything. No book was counted twice: the 10,000 rows became exactly 10,000 books, and no work appears twice. But the **author** was. *Please Look After Mom* lists `Kyung-Sook Shin, 신경숙, Chi-Young Kim`, the same person in English and Korean, so the loader made two authors. The same happened on 49 books (for example `Haruki Murakami, 村上 春樹`), and 68 titles had no English letters at all, mostly Arabic novels.

Abigail first asked to take the non-English characters out. Claude showed that doing it literally would empty 68 titles and turn "GrandPré" into "GrandPr", and offered options. Abigail chose the rule: **drop the other alphabet when there is an English version, convert it when there isn't.** Claude applied it through a lookup file, `data/english_names.csv`, rather than by editing `books.csv`:

- 76 titles became English: a known English title where one exists (*The Blue Elephant*, *Men in the Sun*, *Woe from Wit*), otherwise a translation; the file says which.
- 73 author names became English spellings. Where the English name was already on the book, the two merged, so authors went from 5,833 to 5,809. Translators with no English version were converted, not dropped (the Hebrew translator of *Green Eggs and Ham* became Leah Naor).
- The made-up genres are still guessed from the original text, so every member, copy, loan and barcode stayed identical and the frontend guide's examples still work. A test checks that no title or name in another alphabet remains.

**Another environment problem.** Rebuilding the backend failed: Docker could not download Python packages because Norton 360 on the laptop inspects secure connections and replaces websites' certificates with its own, which the Linux inside Docker doesn't trust. Turning off antivirus protection is the person's decision, not the assistant's, so Claude didn't touch Norton. It updated the running backend without downloading anything, by layering the new code onto the existing image, and added the problem and its fixes to the README's troubleshooting table.

## Round four: lending rules based on renters' fees

During a live working session with the frontend team, Abigail set new
lending rules based on the renter's unpaid fees, and asked for the
application's limitations to be written down (starting with barcode
scanning, which can't be tested without a physical scanner).

| Renter's fee balance | Checkout |
| --- | --- |
| Under $20 | As many books as they like (the old 5-book limit was removed) |
| $20 to $25 | One book at a time: return it before borrowing another |
| Over $25 | No checkout until paid down to $25 or less |
| A book 90+ days overdue | No checkout until it is returned and its fines paid, or bought at its replacement cost |

The first version of the request said "$20 or less, one book at a time";
Claude asked who it applied to, and Abigail's revised note settled it (and
moved the block to $25). Claude chose one boundary and said so: exactly
$25.00 still allows checkout, because the note says "does not exceed $25".

What was built:

- A new `purchases` table for books bought at replacement cost, with
  payments; a loan can now be `Purchased` and a copy `Sold`. The database
  changes update existing databases in place, so teammates didn't lose data.
- One function, `checkout_blockers`, holds every rule and returns plain
  sentences ("Fee balance is $39.24. Pay it down to $25.00 or less to check
  out."). The backend applies it to every checkout, so the frontend can't
  override it: the "hard stop" Abigail asked for.
- Sample data stayed the same for testers mid-session: three loans 90+ days
  overdue were added at the end, with their own random numbers, so no
  existing member, barcode or loan changed. The guides got new checks with
  real renters at each fee level, and the walkthrough test replays them.
- `LIMITATIONS.md` lists what the application doesn't do yet.

The frontend team's repository belongs to them, so Claude didn't change it;
it wrote prompts for each person's Claude to add the screens.

## Round five: daily fines, supervisor overrides, free membership

Still in the live session, Abigail refined the rules:

- **Exactly $25.00 may still rent.** That was already how it worked; the
  documents now say so plainly.
- **Fines update daily, not on return.** An overdue book's fine now exists
  from its first late day and grows $0.25 a day (to $10), counting in the
  renter's balance at once. Rather than a scheduled job that could be
  forgotten or not run on a teammate's laptop, the fines are brought up to
  date whenever fines or balances are looked at, so they are always current.
- **Buying a book wipes its fines**, with a record of why.
- **No membership fees**: it is a public library, so the fee and payment-date
  columns were removed from memberships.
- **Supervisor override with justification**: staff got an `is_supervisor`
  flag; only a supervisor can change or waive a fine or a purchase price,
  a written reason is required, and every override goes into a new
  `fee_overrides` table (who, when, old and new amount, why).

Daily fines changed some test renters' balances, so Claude re-checked every
example in the guides against freshly loaded data and replaced one (member
177, whose overdue books pushed him over $25) with a renter whose balance
doesn't move.

Abigail also asked to pull purchase prices from Amazon. Claude explained
that scraping Amazon's website is against its terms (and blocked by its bot
checks), that Amazon's official Product Advertising API needs an approved
Associates account and keys, and that Google Books' free API refused
requests without a key; the made-up prices are listed as a limitation until
Abigail chooses a source.

## Round six: made-up prices, sample purchases, and a check on the frontend

With real Amazon prices off the table, Abigail asked for made-up purchase
prices. Claude asked which of two things she meant, because they change
different data: realistic prices for the books, or past purchases in the new
purchases table. She chose both.

- **One price per book**, shared by all its copies, shaped like real US
  prices: mass-market paperback $7.99-$9.99, trade paperback $12.99-$18.99,
  hardcover $22.99-$29.99, children's books $6.99-$12.99. Before, every copy
  had its own random $8-$35 price, so two copies of one book could differ.
- **12 past purchases**: 9 paid, 2 part-paid, 1 unpaid, each with the
  overdue fine its purchase wiped and the audit record of that wipe, exactly
  as the app does it live. None went to the members the guides use as
  examples.

As in earlier rounds, the new data used its own random numbers, so no
member, loan or barcode changed while the frontend team was testing. Only
one guide example moved: *The Dispossessed* now costs $24.99 instead of
$21.15.

Asked "is there anything else we need to do?", Claude didn't answer from
memory. It read the frontend team's repository (read-only: Abigail's account
can't change it) and found three places where their finished screens still
used things the backend had just changed that day:

- the **Waive** buttons sent no supervisor or reason, so the backend now
  refused them;
- the member page still showed a membership **fee** and payment date;
- the checkout desk still read the old **5-book limit**.

The prompts already written for the classmates covered the first two, and
Claude added a line for the third.

## Themes for the paper

These are threads from the session that the paper could develop.

**Division of labour between person and AI.** Claude did the searching, designing, coding, testing and writing. Abigail made the decisions that shaped the product (how much of the ERD, where the documents go) and took the actions only a person should: installing software, accepting a license, approving a public release. Claude asked only when an answer would change what got built, and stated its other assumptions openly for review.

**Reuse as a design principle.** Almost nothing was invented from scratch. The ERD, name splitting, genre guessing, sample-data recipe, ISBN repairs and lending numbers all came from weeks 2 to 4. Matching week 4's 703 ISBN warnings exactly was evidence the reuse was faithful.

**The API as a contract between people.** The assignment's point, that separate teams can work in parallel, depends on the contract being clear. Much of the effort went into making it explicit: readable error sentences, a status list with meanings, real example responses, and a guide written for both a person and their AI assistant.

**Changing the contract while the other team builds.** In rounds four to
six the lending rules changed while the frontend team was mid-build. Each
change to an endpoint was recorded in the README's change log, sent to the
team as a ready-made prompt, and kept the sample data stable so their test
examples kept working. Even so, a later read of the frontend found screens
calling things that no longer worked. Separating the frontend from the
backend lets people work in parallel, but every change to the API is a
change to someone else's work.

**Environment problems outweigh code problems.** The code needed one speed fix and worked first time against the database. The longest delay was a missing tool (Docker and WSL), which also shaped the README's troubleshooting table.

**Verification beyond "tests pass".** Passing tests were followed by real web requests, a timing check that found the slow list, and a fresh clone from GitHub that proved the README works for a newcomer.

**What could be better.** The genres and publishers are invented, so some look wrong. The renewal rules (at most 2, none while someone else is waiting) were Claude's defaults and still await Abigail's review; the fee rules that replaced Claude's "unpaid fines don't block borrowing" default came from Abigail in round four. Sample dates age, so loans drift into "overdue" over the weeks unless the data is reset. There is no login: anyone who can reach the API can do anything, which is fine on a laptop for a class but not for a real library.

## Fact sheet

| Item | Value |
| --- | --- |
| Language and framework | Python 3.13, FastAPI 0.115 |
| Database | PostgreSQL 17, in Docker (Docker Desktop 29.9, WSL 2 on Windows) |
| Database driver | psycopg 3 with a connection pool; plain SQL, no ORM |
| Tables | 14: the 12 of the week 2 ERD, plus `purchases` and `fee_overrides` (round five) |
| API routes | 70 counting the 4 documentation pages (62 on the first day) |
| Automated tests | 38, about 40 seconds (28 on the first day) |
| Books loaded | 10,000 (703 without a usable ISBN) |
| Sample data | 5,809 authors (5,833 before round three), 16,782 copies, 300 members, 6 staff (2 supervisors), 711 memberships (free), 7,607 loans, 1,703 fines (plus the daily fines on overdue books, created when the data loads), 109 reservations, 12 purchases, 12 fee overrides |
| Book prices | Made up, one per book: $6.99-$29.99, shaped like real paperback and hardcover prices |
| Commits on GitHub | 12 by 5 December 2026 |
| First start on a new computer | About 10 seconds once Docker images are downloaded |
| Reset to the starting data | About 7 seconds, one command |
| Book list speed | About 330 ms → 15-50 ms after the fix |
| Files in the first commit | 35 |
| Repository | [ACRuby/language-of-computation-week6-assignment-backend](https://github.com/ACRuby/language-of-computation-week6-assignment-backend) (public) |

![The work ran in order, with one stop to install Docker and WSL: find earlier weeks 2-4 work, agree scope with Abigail, design the database, write API, tests and docs, stop to install Docker and WSL, run 28 tests (all pass), run the full system and fix the slow list, publish after approval, fresh clone from GitHub, write this story.](images/order-of-work.png)

Everything before the stop could be done without a database; everything after it needed Docker running. Rounds two to six (27 November to 5 December) came after this story was first written.
