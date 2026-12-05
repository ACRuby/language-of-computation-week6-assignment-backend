# language-of-computation-week6-assignment-backend

> [!IMPORTANT]
> ## 👉 Frontend team: START HERE → [FRONTEND_GUIDE.md](FRONTEND_GUIDE.md)
>
> **You don't need to read anything else on this page.**
>
> 1. **Open [FRONTEND_GUIDE.md](FRONTEND_GUIDE.md)** and do sections 1–5 (both of you).
> 2. **Then follow your own checklist**, where every prompt is ready to copy:
>    - **Person A → [STEPS_PERSON_A.md](STEPS_PERSON_A.md)**
>    - **Person B → [STEPS_PERSON_B.md](STEPS_PERSON_B.md)**
>
> **Writing the paper?** Go to **[docs/PROCESS_STORY.md](docs/PROCESS_STORY.md)**.

The **backend** for our team's library application (Language of Computation,
week 6): a Python [FastAPI](https://fastapi.tiangolo.com/) web API with a
PostgreSQL database, both running in Docker.

It holds books, copies, authors, publishers, categories, members,
memberships, staff, loans, fines and reservations (the 12-table library ERD
from week 2, in [`docs/erd.md`](docs/erd.md)). It loads all 10,000 books from
[goodbooks-10k `books.csv`](https://raw.githubusercontent.com/zygmuntz/goodbooks-10k/master/books.csv)
plus made-up staff, members, copies, loans, fines and reservations from the
CSV files in [`data/sample/`](data/sample/README.md).

**Frontend team, start with [`FRONTEND_GUIDE.md`](FRONTEND_GUIDE.md)**: a
step-by-step guide in plain language, with prompts to paste into Claude Code
and what you should see at each step. No programming background needed.
The technical details (every endpoint and its JSON) are in
[`API_REFERENCE.md`](API_REFERENCE.md), which Claude reads for you.

**How this backend was built:** [`docs/PROCESS_STORY.md`](docs/PROCESS_STORY.md)
tells the story of the process, step by step, as source material for a paper.

**What it doesn't do yet:** [`LIMITATIONS.md`](LIMITATIONS.md) lists the
application's limitations (for example, barcode scanning hasn't been tested
with a real scanner).

### The lending rules

| Rule | Value |
|---|---|
| Loan period | 21 days; up to 2 renewals of 21 days each |
| Fee balance under $20 (unpaid fines + unpaid book purchases) | As many books as they like |
| Fee balance $20 to $25 | One book at a time: return it before borrowing another |
| Fee balance over $25 | No checkout until paid down to $25 or less (exactly $25.00 is allowed) |
| A book 90 or more days overdue | No checkout until it is returned and its fines are paid, or it is bought at its replacement cost |
| Overdue fine | $0.25 a day, at most $10, **updated daily**: it grows each day the book is out and counts in the balance straight away |
| Buying a book | Wipes that book's unpaid fines |
| Supervisor override | Only supervisors (staff with `is_supervisor`) may change or waive a fee, and a written reason is required; every override is recorded |
| Membership | Free (a public library): no membership fees |

The backend enforces every rule on every checkout, so no screen can get
around them. The numbers are in `app/config.py`.

---

## Running the backend on your computer (Mac or Windows)

These steps are written so you can paste this README into Claude Code and
say *"follow the README to run the backend"*.

### What you need (install once)

1. **Docker Desktop**: <https://www.docker.com/products/docker-desktop/>
   - **Windows**: during setup, keep "Use WSL 2" ticked. If it asks to
     install or update WSL, say yes and restart the computer.
   - **Mac**: pick the download for your chip (Apple Silicon or Intel, shown
     in  → About This Mac).
   - Open Docker Desktop and wait until it says it is **running** (whale icon in
     the menu bar / system tray stops animating).
2. **Git**: Mac: run `git --version` in Terminal; if it isn't installed, macOS
   offers to install it. Windows: <https://git-scm.com/download/win>.

You do **not** need Python or PostgreSQL on your computer; Docker supplies both.

### Start it

Mac: use **Terminal**. Windows: use **PowerShell**. The commands are the same on both.

```bash
git clone https://github.com/ACRuby/language-of-computation-week6-assignment-backend.git
cd language-of-computation-week6-assignment-backend
docker compose up -d --build
```

The first start takes a minute or two: Docker downloads PostgreSQL and Python,
then the API creates the tables and loads the 10,000 books and sample data.

### Check that it works

Open these in a browser:

| Address | What you should see |
|---|---|
| <http://localhost:8000/health> | `{"status":"ok"}` |
| <http://localhost:8000/docs> | Interactive documentation of every endpoint; you can try them here |
| <http://localhost:8000/books?page_size=3> | The three most-rated books as JSON, starting with *The Hunger Games* |

Or from the terminal:

```bash
docker compose ps                 # both "db" and "api" should be "running" / "healthy"
curl http://localhost:8000/health
```

(On Windows PowerShell, `curl` may be an alias; use `curl.exe http://localhost:8000/health`.)

If `/health` doesn't answer, look at the API's log: `docker compose logs api`.
While the data is loading it prints `Empty database: loading books.csv...`;
wait until you see `Application startup complete`.

### Everyday commands

| I want to... | Command |
|---|---|
| Get the latest backend after the backend owner says it changed | `git pull` then `docker compose up -d --build` |
| Stop the backend (data is kept) | `docker compose down` |
| Start it again | `docker compose up -d` |
| See the API's log | `docker compose logs -f api` (Ctrl+C to stop watching) |
| Put the sample data back the way it started (undo everything you created, checked out, etc.) | `docker compose exec api python -m app.seed --reset` |
| Delete the database completely and rebuild it from scratch | `docker compose down -v` then `docker compose up -d --build` |
| Look inside the database with SQL | `docker compose exec db psql -U library` (type `\q` to leave) |

The sample data comes from the files in `data/sample/`, so everyone has the
same members and barcodes. Its dates are moved to **the day the data was
loaded**, so after a few weeks most loans are overdue. Run the reset command
above to refresh them.

### If something goes wrong

| Problem | Fix |
|---|---|
| `docker: command not found` / `not recognized` | Docker Desktop isn't installed, or the terminal was open before you installed it. Install it, then open a new terminal. |
| `Cannot connect to the Docker daemon` / `error during connect` | Docker Desktop isn't running. Open it and wait until it says running. |
| `port is already allocated` for 8000 | Something else uses port 8000. Stop it, or change `"8000:8000"` to `"8001:8000"` in `docker-compose.yml` and use `http://localhost:8001`. (Don't commit that change.) |
| `port is already allocated` for 5433 | Change `"5433:5432"` to `"5434:5432"`. Only the database's outside port changes; the API is unaffected. |
| The frontend gets a CORS error | The API allows every origin, so this usually means the API is not running or the URL is wrong. Check `http://localhost:8000/health` first. |
| Windows: Docker Desktop says WSL is missing or outdated | In PowerShell **as administrator**: `wsl --update`, then restart. |
| Changes from `git pull` don't show up | You need `--build`: `docker compose up -d --build`. |
| The build fails with `CERTIFICATE_VERIFY_FAILED` while installing packages | Antivirus software that scans secure (HTTPS/SSL) connections, such as Norton 360's Web Shield, replaces websites' certificates with its own, which Docker doesn't trust. Try another network, or turn that scanning off only while the build runs (a few minutes), then turn it back on. It's only needed the first time; later builds reuse the downloaded packages. |

### Time zone

"Today" (for due dates and overdue fines) is the date in `America/Denver`. To
use another zone, create a file named `.env` next to `docker-compose.yml`
containing, for example, `LIBRARY_TIMEZONE=America/New_York`, then run
`docker compose up -d`.

---

## For the backend owner

### Project layout

```
docker-compose.yml   the two containers: db (PostgreSQL 17) and api (this app)
Dockerfile           how the api container is built
data/books.csv       goodbooks-10k, unchanged
data/english_names.csv  English versions of the 76 titles and 73 author names
                     that books.csv writes in other alphabets (applied on load)
data/sample/         the fake library data, one CSV per table (see its README)
app/
  main.py            starts the app: tables, sample data, routers, CORS
  schema.sql         every table, rule, trigger and view (the ERD)
  config.py          settings and the library rules (21-day loans, fines...)
  circulation.py     checkout, return, renew, lost, holds, payments
  queries.py         SQL shared by several endpoints, and paging
  models.py          the JSON shapes (Pydantic); they also draw /docs
  routers/           the endpoints, one file per area
  catalog.py         reads the real books and authors from books.csv
  sample_data.py     makes the fake data files in data/sample/
  seed.py            loads books.csv and data/sample/ into the database
  isbn.py            ISBN checks and repairs from week 4
  db.py, errors.py, clock.py
tests/               automated tests (pytest)
docs/erd.md          the ERD and what changed since week 2
docs/PROCESS_STORY.md  how the backend was built (for the paper), images in docs/images/
FRONTEND_GUIDE.md    step-by-step guide for the frontend team (plain language)
STEPS_PERSON_A.md    Person A's checklist, every prompt ready to copy
STEPS_PERSON_B.md    Person B's checklist, every prompt ready to copy
frontend-starter/CLAUDE.md  rules the frontend team's Claude reads every session
API_REFERENCE.md     every endpoint and its JSON, for the frontend's Claude
```

### Changing the fake data

The data in `data/sample/` is made by `app/sample_data.py`. To make it again
(for example with different people), run `python -m app.sample_data`, then
reset the database. The member numbers and barcodes used as examples in
`FRONTEND_GUIDE.md` section 7 (and the STEPS files) must then be updated to match.

### Running the tests

The tests need the database container and Python 3.13 on your computer. They
use a separate database, `library_test`, so they never touch the data the
API serves.

```bash
docker compose up -d db
python -m venv .venv
# Windows:  .venv\Scripts\activate        Mac:  source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -v
```

There are 31 tests: the catalog (`tests/test_catalog.py`), every lending rule
(`tests/test_circulation.py`), loading all of `books.csv` and the sample data
and checking it obeys the rules (`tests/test_seed.py`), and the walkthrough
in `FRONTEND_GUIDE.md` and the STEPS files (`tests/test_frontend_guide.py`), so the
examples promised there really work. They take about 30-40 seconds.

### When you change an endpoint

1. Run the tests.
2. Update `API_REFERENCE.md` (and `FRONTEND_GUIDE.md` if a step changes) and
   add a line to the change log below.
3. Push, and tell the frontend team to run `git pull` and `docker compose up -d --build`.

## Change log

| Date | Change |
|---|---|
| 2026-12-05 | **Fake book prices**: every book has one made-up price shaped like real US prices ($7.99-$29.99; all copies of a book the same), used as the replacement cost and purchase price. **Sample purchases**: 12 past purchases (9 paid, 2 part-paid, 1 unpaid) with their wiped fines and audit records (`data/sample/purchases.csv`, `fee_overrides.csv`). Guide example: *The Dispossessed* (LIB103718) now costs $24.99. Members, loans and barcodes unchanged. No endpoint changed. |
| 2026-12-05 | **Fines update daily** (an overdue book's fine grows each day it's out and counts in the balance at once). **Buying a book wipes its fines.** **Supervisor override**: staff get `is_supervisor` (sample: 1 and 2); new `POST /fines/{id}/override` and `POST /purchases/{id}/override`; `POST /fines/{id}/waive` now **requires** `{"staff_id", "reason"}` from a supervisor; audit trail `GET /fee-overrides`; fines and purchases have `overridden`. **No membership fees** (public library): `fee_paid` and `payment_date` removed from memberships; `/rules` drops `membership_fees` and adds `fines_update`. Guide examples: member 52 replaces 177; Hana Adams now owes $8.00. |
| 2026-12-05 | **New lending rules** (renters' fees): under $20 no limit on books; $20-$25 one book at a time; over $25 no checkout until paid down; a book 90+ days overdue blocks checkout until returned and its fines paid, or bought. **New:** `purchases` table; `POST /loans/{id}/purchase`; `GET /purchases`, `GET /purchases/{id}`, `POST /purchases/{id}/payments`; `GET /members/{id}/purchases`; `?status=long_overdue` and `?status=purchased` on `/loans`. **Changed:** member detail adds `checkout_rule` and `long_overdue_loans`, and `balance_due` now includes unpaid purchases; `/rules` drops `max_open_loans` and adds `fee_one_book_at`, `fee_block_over`, `long_overdue_days`; `/stats` adds `long_overdue_loans` and `unpaid_purchases_total`; new statuses: loan `Purchased`, copy `Sold`; checkout refusals start "Member can't check out:". Sample data: 3 loans 90+ days overdue added (members 114, 164, 245); everything else unchanged. Added `LIMITATIONS.md`. |
| 2026-12-05 | Titles and author names written in other alphabets now show in English (`data/english_names.csv`); the same person listed in two alphabets is one author (5,833 → 5,809 authors). Still 10,000 books; members, copies, loans and barcodes unchanged. Run `docker compose up -d --build`, then reset the data, to see it. No endpoint changed. |
| 2026-11-27 | Frontend instructions made simpler: every prompt in a box with a copy button; a "How to use Claude Code" section; a rules file (`frontend-starter/CLAUDE.md`) that the frontend team's Claude reads every session; one start-to-finish checklist each for Person A and Person B (`STEPS_PERSON_A.md`, `STEPS_PERSON_B.md`). No endpoint changed. |
| 2026-11-27 | `FRONTEND_GUIDE.md`: how two people can split the frontend (who builds which screens, setup, working rules). No endpoint changed. |
| 2026-11-27 | Added `docs/PROCESS_STORY.md`, the story of how the backend was built (with its two diagrams in `docs/images/`). No endpoint changed. |
| 2026-11-27 | The fake data now lives in `data/sample/*.csv` (same for everyone; dates move to the load day). `FRONTEND_GUIDE.md` rewritten as a plain-language, step-by-step guide; the technical details moved to `API_REFERENCE.md`. No endpoint changed. |
| 2026-11-27 | First version: all 12 tables and every endpoint. |
