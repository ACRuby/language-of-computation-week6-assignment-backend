# Person B: your steps, from start to finish

**You build:** the circulation desk screens (members, checkout, return,
overdue, fines, reservations).
**Your teammate (Person A) builds:** the browsing screens and the shared
setup. Person A goes first, so you'll wait for their invitation in step B1.

Work down this page in order. Paste each grey box into Claude Code (copy
button at the box's top right), wait for Claude to finish, then tick the
"Check it" boxes before moving on. Stuck? See section 9 of
[FRONTEND_GUIDE.md](FRONTEND_GUIDE.md).

## Before you start

- [ ] I've read sections 1-3 of [FRONTEND_GUIDE.md](FRONTEND_GUIDE.md).
- [ ] I've done sections 4 and 5 (setup, backend running, CLAUDE.md copied).
- [ ] My computer is signed in to GitHub (guide section 4.5).
- [ ] I've sent Person A my **GitHub username**.

---

## Step B1: accept Person A's invitation

Person A invites you to their frontend on GitHub (their step A3). That
comes after their steps A1 and A2, which take about an hour. While you
wait, you can open the backend's instruction page
(<http://localhost:8000/docs>) or look at the test data in section 7 of the
guide.

You'll get an email from GitHub saying you've been invited to collaborate.

1. Open the email and click **View invitation**.
2. Click **Accept invitation**.
3. Person A also sends you the link to the repository. Keep it for step B2.

**No email?** Check your spam folder. Or sign in to <https://github.com>
and open the link Person A sent you: the invitation appears at the top of
the page.

**Check it:**

- [ ] You've accepted the invitation.
- [ ] You have the repository link from Person A.

## Step B2: get the frontend on your computer

Start a **new conversation** in your project folder, then paste this.
**Replace the part in square brackets at the end with Person A's link.**

```text
I'm Person B. Clone my teammate's frontend into a folder called frontend in this folder, next to the backend folder. Install what it needs, start it, and give me the link to open. Also read API_REFERENCE.md in the backend folder completely: I'll build the desk screens in frontend/src/pages/desk/. The link to clone: [paste the link Person A sent you]
```

**Check it:**

- [ ] The link opens the app, with a menu.
- [ ] Your screens (Members, Checkout, Return, Overdue, Fines,
      Reservations) say "Coming soon".

## Step B3: members (screen 3)

```text
I'm Person B. Build screen 3 from section 7 of API_REFERENCE.md in frontend/src/pages/desk/, replacing its "Coming soon" page: a members list with search, and a member page with their loans, fines, reservations and memberships, and the "can borrow" warning. Add the member page through the router file Person A set up in frontend/src/pages/desk/. Only change files in frontend/src/pages/desk/. Then give me the link and tell me what to click to check it. Commit and push it as well.
```

**Check it:**

- [ ] Searching `Jonah Adams` finds member **58**. His page says he can
      borrow and has no books out.
- [ ] Member **259, Dorothy Allen** shows a clear warning: "Member status is
      Suspended."
- [ ] Member **95, Hana Adams** shows she owes **$8.00** and has **1**
      overdue book. (Her overdue book's fine grows by $0.25 every day, so
      this number goes up until you reset the data.)
- [ ] Claude says your work is saved (committed and pushed). The first
      time, Claude may say you need to sign in to GitHub: do section 4.5
      of the guide (steps 3-6), then ask Claude *"Try pushing again."*

Something doesn't match? Tell Claude what you saw; it fixes it and saves
again. Running these checks a second time? Reset the data first (guide
section 7), because the first run changed it.

## Step B4: checkout desk (screen 4)

```text
I'm Person B. Build screen 4 from section 7 of API_REFERENCE.md in frontend/src/pages/desk/, replacing its "Coming soon" page: the checkout desk, where I pick a member and type a barcode to check a copy out. When I pick a member, show their fee balance and checkout rule, and if they can't check out, show every reason in red and disable checkout (a hard stop with no override, as section 5 of API_REFERENCE.md says). Show the backend's message when it refuses. Only change files in frontend/src/pages/desk/. Then tell me what to click to check it. Commit and push it as well.
```

**Check it** (in this order):

- [ ] Member **58 (Jonah Adams)** + barcode **LIB100002** → success. The
      screen shows *Harry Potter and the Sorcerer's Stone*, due in 21 days.
- [ ] Member **90 (Olivia Scott)** + barcode **LIB100002** again → refused.
      The copy is already out.
- [ ] Member **259 (Dorothy Allen)** + barcode **LIB100001** → refused,
      because she is suspended.
- [ ] Member **147 (Noah Jackson)** + barcode **LIB100001** → **success**. He
      already has 5 books out, but owes under $20, so there's no limit.
- [ ] Member **58** + barcode **LIB100026** → refused: that copy is Lost.
- [ ] Member **52 (Isabella Carter)** → she owes **$23.98** and has 2 books
      out, so checkout is disabled: "only one book at a time".
- [ ] Member **43 (Jonah Mitchell)** → owes **$39.24**, so checkout is
      disabled until he pays down to $25.00 or less.
- [ ] Member **164 (Liam Chen)** → disabled: a book (**LIB111768**) is 90
      or more days overdue.
- [ ] Member **250 (Evelyn Carter)** + barcode **LIB100003** → **success**:
      she owes $20.80 but has nothing out, so one book is allowed. Then
      barcode **LIB100004** for her → refused: one book at a time.
- [ ] Claude says your work is saved.

Something doesn't match? Tell Claude what you saw; it fixes it and saves
again. Running these checks a second time? Reset the data first (guide
section 7), because the first run changed it.

A refusal with a clear message is **correct**. It means the backend's rules
are working and your screen is showing them.

## Step B5: return desk (screen 5)

```text
I'm Person B. Build screen 5 from section 7 of API_REFERENCE.md in frontend/src/pages/desk/, replacing its "Coming soon" page: the return desk, where I type a barcode to check a copy back in. Show any fine, and make a very visible alert when the copy must go on the hold shelf for someone. Only change files in frontend/src/pages/desk/. Then tell me what to click to check it. Commit and push it as well.
```

**Check it:**

- [ ] Barcode **LIB100002** (the one you checked out in step B4) → returned
      on time, no fine.
- [ ] Barcode **LIB101263** (*Shutter Island*, very overdue) → returned with
      a **$10.00** fine. That's the most a fine can be.
- [ ] Barcode **LIB101775** (*Dolores Claiborne*) → an alert to put it on
      the hold shelf for **Olivia Scott**, who reserved it.
- [ ] Claude says your work is saved.

Something doesn't match? Tell Claude what you saw; it fixes it and saves
again. Running these checks a second time? Reset the data first (guide
section 7), because the first run changed it.

## Step B6: overdue, fines and reservations (screens 6, 7, 8)

```text
I'm Person B. Build screens 6, 7 and 8 from section 7 of API_REFERENCE.md in frontend/src/pages/desk/, replacing their "Coming soon" pages: the overdue list, fines (with a Pay button, and supervisor-only Waive and Change amount buttons that ask which supervisor and require a reason, as section 6.8 of API_REFERENCE.md says), and reservations / hold shelf. Build them one at a time and show me each before moving on. Only change files in frontend/src/pages/desk/. Commit and push them as well.
```

**Check it:**

- [ ] The overdue list shows about 80 loans, the most overdue first
      (*Shutter Island* is gone if you returned it in step B5).
- [ ] On the fines screen, paying part of a fine lowers what is owed.
- [ ] Supervisor override: on *Shutter Island*'s $10.00 fine (from step
      B5), choose **Change amount**. With staff **3 (Priya Natarajan)** it's
      refused: she isn't a supervisor. With **2 (Daniel Reyes)**, new amount
      **5.00** and a reason → the fine is now $5.00, marked as changed by a
      supervisor, and the reason shows in its history. Leaving the reason
      empty is refused.
- [ ] The hold shelf shows **LIB103346** (*Zealot*) waiting for **Nora
      Thomas (member 78)**.
- [ ] On the checkout desk, **LIB103346** to member **58** is refused
      ("held for another member"), but to member **78** it works.
- [ ] Claude says your work is saved.

Something doesn't match? Tell Claude what you saw; it fixes it and saves
again. Running these checks a second time? Reset the data first (guide
section 7), because the first run changed it.

## Step B7: books 90+ days overdue (return and pay, or buy)

```text
I'm Person B. Build the long-overdue part of section 7 of API_REFERENCE.md in frontend/src/pages/desk/: on the member page and the overdue list, highlight loans 90 or more days overdue and give each a "Buy this book" button that shows the price (the copy's replacement cost) and calls POST /loans/{loan_id}/purchase (section 6.10). Add a Purchases tab on the member page, and list unpaid purchases on the fines screen, each with a Pay button. Only change files in frontend/src/pages/desk/. Then tell me what to click to check it. Commit and push it as well.
```

**Check it:**

- [ ] Return barcode **LIB115845** (*The Single Girl's To-Do List*, 150
      days overdue) → **$10.00** fine. Member **245 (Elijah Harris)** still
      can't check out: the fine must be paid first. Pay it on the fines
      screen → now he can (try **LIB100004**).
- [ ] Member **114 (Jonah Roberts)** owes **$10.00**: the fine on his book
      **LIB103718** (*The Dispossessed*, 90+ days overdue). Click **Buy this
      book** → price **$24.99**. His $10.00 fine is wiped, so he now owes
      exactly $24.99, and he still can't check out until it's paid. Pay
      $24.99 → now he can (try **LIB100005**).
- [ ] Claude says your work is saved.

Something doesn't match? Tell Claude what you saw; it fixes it and saves
again. Running these checks a second time? Reset the data first (guide
section 7), because the first run changed it.

When you're done testing, put the data back with the reset prompt in
section 7 of the guide.

## Step B8: test everything together

See [Testing together](#testing-together) below.

---

## Every work session

1. Open **Docker Desktop** and wait for "Engine running".
2. Open Claude Code in your project folder and start a **new
   conversation**.
3. Paste:

```text
I'm Person B. Start the backend and my frontend. Get the latest version of the frontend from GitHub first. Then give me the link to open.
```

4. Do your next step on this page.
5. When you're done for the day:

```text
Save my work to GitHub, then stop the frontend and the backend.
```

## If you need something outside your folder

The menu, the `api()` helper and the styles belong to Person A. If you need
something changed there (for example a new menu link, or a different button
colour), **don't let Claude change it**. Message Person A with what you
need. When they say it's done, paste:

```text
I'm Person B. Get the latest version of the frontend from GitHub and restart it.
```

## Testing together

Do this once both of you have a few screens working, and again at the end.

1. Both of you start a new conversation and paste your "Every work
   session" prompt, so you both have the latest version.
2. Both of you reset the data:

```text
Reset the backend's data to the original sample data, using the command in its README.
```

3. Each of you, on your own computer, goes through **all** the "Check it"
   lists: Person A's (steps A4 to A7 in [STEPS_PERSON_A.md](STEPS_PERSON_A.md))
   and Person B's (steps B3 to B7 on this page).
4. If something doesn't match, tell each other. The person who owns that
   screen asks Claude to fix it.

## You're done when

- [ ] All your "Check it" boxes are ticked.
- [ ] Person A's are too, on both computers.
- [ ] Your latest work is on GitHub.
