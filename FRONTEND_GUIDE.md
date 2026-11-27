# Frontend Guide: start here

**This guide is for you if you're building the screens of our library app
and you don't have a programming background.** You don't need to write code.
Claude Code writes it. Your job is to:

1. paste the prompts in this guide into Claude Code, one at a time;
2. open the page Claude gives you and check it against the "Check it" list;
3. tell Claude, in your own words, what to change.

Each step says exactly what to type and what you should see. If what you see
is different, section 8 tells you what to do.

**Contents**

1. [How the pieces fit together](#1-how-the-pieces-fit-together)
2. [Words you'll see](#2-words-youll-see)
3. [One-time setup](#3-one-time-setup)
4. [Start the backend](#4-start-the-backend)
5. [Build the screens, one at a time](#5-build-the-screens-one-at-a-time)
6. [Test examples you can use](#6-test-examples-you-can-use)
7. [Every time you sit down to work](#7-every-time-you-sit-down-to-work)
8. [When something goes wrong](#8-when-something-goes-wrong)
9. [When the backend is updated](#9-when-the-backend-is-updated)
10. [Tips for working with Claude](#10-tips-for-working-with-claude)
11. [Working as a pair: splitting the screens between two people](#11-working-as-a-pair-splitting-the-screens-between-two-people)

> **Two of you building the frontend?** Read section 11 before you start.
> Only one of you does Prompt 1; the other joins after.

---

## 1. How the pieces fit together

Think of the app as a restaurant.

| Restaurant | Our app | Who builds it |
|---|---|---|
| The pantry, where the food is stored | The **database**: every book, member and loan | Abigail (done) |
| The kitchen, which follows the recipes and the rules | The **backend**, also called the **API** | Abigail (done) |
| The dining room and the menu, what guests see and touch | The **frontend**: the screens in a web browser | **You** |

Guests never walk into the kitchen; they order through a waiter. In the same
way, your screens never touch the database. They send requests to the
backend, and the backend answers.

The backend also **enforces the library's rules**. If a librarian tries to
lend a sixth book to someone, the backend says no and explains why ("Member
already has 5 books out, the most allowed."). Your screens just show that
message. You never have to program the rules yourself.

## 2. Words you'll see

| Word | What it means |
|---|---|
| **Backend / API** | The part Abigail built. It holds the data and the rules and answers requests. It runs on your own computer, at the address `http://localhost:8000`. |
| **Frontend** | The part you build: the web pages people click on. |
| **localhost** | "This computer." `http://localhost:8000` is a web page served by your own laptop, not the internet. Only you can see it. |
| **Port** | The number after `localhost:`. The backend uses `8000`; your frontend will use another, like `5173`. Two programs, two numbers. |
| **Docker / Docker Desktop** | A program that runs the backend in a sealed box, so it works the same on every computer. It must be open (running) whenever you work. |
| **Git / GitHub** | Git keeps versions of files, like "track changes". GitHub is a website that stores them. Abigail's backend is on GitHub. |
| **Clone** | Download a copy of a project from GitHub. |
| **Terminal** | A window where you type commands. Claude Code runs most commands for you, so you'll rarely need it yourself. |
| **Node.js** | A program your frontend needs in order to run. You install it once. |
| **React / Vite** | The tools Claude will use to build your web pages. You don't need to learn them. |
| **Endpoint** | One thing the backend can do, like "search books" or "check out a copy". |
| **Book vs copy** | A *book* is a title (*The Hunger Games*). A *copy* is one physical book on the shelf, with its own **barcode** (like `LIB100001`). People check out copies. |
| **Commit** | A saved version of your work in Git that you can go back to. |

## 3. One-time setup

Do this once. If Abigail or a teammate already helped you install something,
skip that step.

### 3.1 Install Docker Desktop

- Go to <https://www.docker.com/products/docker-desktop/> and download it.
  - **Mac:** pick the version for your chip. To see which you have, click the
    Apple menu () → **About This Mac**. "Apple M1/M2/M3..." means Apple
    Silicon; "Intel" means Intel.
  - **Windows:** keep **"Use WSL 2"** ticked during installation. If it asks
    to install or update WSL, say yes and restart the computer.
- Open Docker Desktop. Accept the agreement; you can skip signing in.
- **You should see:** the Docker Desktop window, saying **"Engine running"**
  at the bottom left (green).

### 3.2 Install Node.js

- Go to <https://nodejs.org> and download the version marked **LTS**.
- Open the installer and accept all the defaults.

### 3.3 Install Git (Windows only)

- **Windows:** go to <https://git-scm.com/download/win>, download, and
  accept all the defaults.
- **Mac:** nothing to do now. If your Mac later asks to install "command line
  developer tools", click **Install**.

### 3.4 Make a project folder

Make a new, empty folder for this project, for example
`Documents/library-project`, and open Claude Code in that folder.

### 3.5 Ask Claude to check everything

Paste this into Claude Code:

> Check whether Docker Desktop is running, and whether Git and Node.js are
> installed on this computer. Tell me in plain language what is missing and
> exactly what I should click to fix it. Don't install anything yourself.

**You should see:** Claude says Docker, Git and Node.js are all ready. If
something is missing, follow what it says, then ask it to check again.

## 4. Start the backend

Make sure Docker Desktop is open, then paste this into Claude Code:

> Clone https://github.com/ACRuby/language-of-computation-week6-assignment-backend
> into this folder. Follow its README.md to start the backend with Docker,
> and confirm that http://localhost:8000/health says ok. Never change
> anything inside that backend folder. Explain what you did in plain
> language.

The first time takes a minute or two (Docker downloads what it needs).

**Check it:**

1. Open <http://localhost:8000/health> in your browser. You should see
   `{"status":"ok"}`.
2. Open <http://localhost:8000/docs>. You should see a page titled
   **Library API** with a long list of coloured bars. This is the backend's
   own instruction page.
3. Try one: click the blue bar **GET /books**, then **Try it out**, then the
   blue **Execute** button. Scroll down: you should see text starting with
   `"items"` and *The Hunger Games*. That's the raw answer your screens
   will turn into something nice.

## 5. Build the screens, one at a time

Paste one prompt, wait for Claude to finish, then do the "Check it" list
before moving on. **Don't paste the next prompt until the current screen
works.**

### Prompt 1: set up the frontend and the catalog page

*(Working as a pair? Only **Person A** does this prompt. See section 11.)*

> Read the file API_REFERENCE.md in the backend folder completely. It
> describes everything the backend can do, and section 11 has notes for you.
> Then create my frontend in a new folder called `frontend` next to the
> backend folder, using React with Vite. Build screen 1 from section 7 of
> API_REFERENCE.md (catalog / search). Start the frontend and give me the
> link to open. Explain each step in plain language.

**Check it:**

- [ ] The page opens (the link usually looks like `http://localhost:5173`).
- [ ] You see a list of books with covers. The first is *The Hunger Games*.
- [ ] Typing `harry potter` in the search box shows Harry Potter books.
- [ ] Ticking "available now" (or similar) changes the list.
- [ ] Going to page 2 shows different books.

### Prompt 2: book detail page

> Build screen 2 from section 7 of API_REFERENCE.md: clicking a book in the
> catalog opens its detail page. Then tell me what to click to check it.

**Check it:**

- [ ] Clicking *The Hunger Games* opens a page with its big cover, author
      (Suzanne Collins), and a list of copies.
- [ ] Its copy, barcode **LIB100001**, shows as **Available**.

### Prompt 3: members

> Build screen 3 from section 7 of API_REFERENCE.md: a members list with
> search, and a member page with their loans, fines, reservations and
> memberships, and the "can borrow" warning. Then tell me how to check it.

**Check it:**

- [ ] Searching `Jonah Adams` finds member **58**. His page says he can
      borrow and has no books out.
- [ ] Member **259, Dorothy Allen** shows a clear warning: "Member status is
      Suspended."
- [ ] Member **95, Hana Adams** shows she owes **$2.25** and has **1**
      overdue book.

### Prompt 4: checkout desk

> Build screen 4 from section 7 of API_REFERENCE.md: the checkout desk,
> where I pick a member and type a barcode to check a copy out. Show the
> backend's message when it refuses.

**Check it** (do them in this order):

- [ ] Member **58 (Jonah Adams)** + barcode **LIB100002** → success. The
      screen shows *Harry Potter and the Sorcerer's Stone*, due in 21 days.
- [ ] Member **90 (Olivia Scott)** + barcode **LIB100002** again → refused.
      The copy is already out.
- [ ] Member **259 (Dorothy Allen)** + barcode **LIB100001** → refused,
      because she is suspended.
- [ ] Member **147 (Noah Jackson)** + barcode **LIB100001** → refused: he
      already has 5 books.
- [ ] Member **58** + barcode **LIB100026** → refused: that copy is Lost.

A refusal with a clear message is **correct**. It means the backend's rules
are working and your screen is showing them.

### Prompt 5: return desk

> Build screen 5 from section 7 of API_REFERENCE.md: the return desk, where
> I type a barcode to check a copy back in. Show any fine, and make a very
> visible alert when the copy must go on the hold shelf for someone.

**Check it:**

- [ ] Barcode **LIB100002** (the one you just checked out) → returned on
      time, no fine.
- [ ] Barcode **LIB101263** (*Shutter Island*, very overdue) → returned with a
      **$10.00** fine. That's the most a fine can be.
- [ ] Barcode **LIB101775** (*Dolores Claiborne*) → an alert to put it on
      the hold shelf for **Olivia Scott**, who reserved it.

### Prompt 6: overdue, fines, reservations and dashboard

> Build screens 6, 7, 8 and 9 from section 7 of API_REFERENCE.md: the overdue
> list, fines (with pay and waive buttons), reservations / hold shelf, and a
> dashboard home page with the numbers. Add a menu to move between all the
> screens.

**Check it:**

- [ ] The overdue list shows about 75 loans, the most overdue first
      (*Shutter Island* will be gone if you returned it). The number grows
      a little each day until you reset the data.
- [ ] On the fines screen, paying part of a fine lowers what is owed.
- [ ] The hold shelf shows **LIB103346** (*Zealot*) waiting for **Nora
      Thomas (member 78)**.
- [ ] Checking out **LIB103346** to member **58** is refused ("held for
      another member"), but checking it out to member **78** works.
- [ ] The dashboard shows 10,000 books and 300 members.

### Prompt 7 (optional): admin screens

> Build screen 10 from section 7 of API_REFERENCE.md: simple pages to add
> and edit books, authors, categories, publishers and staff.

### After every screen

> Make a Git commit in the frontend folder with a short description of what
> works now.

This saves a version you can always go back to.

## 6. Test examples you can use

Everyone gets **the same fake data**, so these examples work on every
computer. (Only the dates move, so there are always some books due and some
overdue.)

| What | Example |
|---|---|
| A member who can borrow, no books out | **58, Jonah Adams** |
| A suspended member | **259, Dorothy Allen** |
| A member whose membership expired | **27, Emma Adams** |
| A member who already has 5 books | **147, Noah Jackson** |
| A member with an overdue book and a fine | **95, Hana Adams** |
| Copies on the shelf | **LIB100001** *The Hunger Games*, **LIB100002** *Harry Potter and the Sorcerer's Stone*, **LIB100003** *Twilight* |
| A very overdue copy | **LIB101263** *Shutter Island* |
| A copy that people are waiting for | **LIB101775** *Dolores Claiborne* (Olivia Scott is first in line) |
| A copy on the hold shelf | **LIB103346** *Zealot*, held for **78, Nora Thomas** |
| A lost copy / a damaged copy | **LIB100026** / **LIB101432** |
| Staff | **1** Margaret Okafor, **2** Daniel Reyes, **3** Priya Natarajan, **4** Tom Becker, **5** Lucy Hammond; **6** Victor Salas has left (Inactive) |

**Want to see all of it?** The fake data is in the backend folder under
`data/sample/`, one file per kind of thing (`members.csv`, `book_copies.csv`,
`loans.csv`...). Double-click a file to open it in Excel or Numbers. **Look,
but don't edit.** The app reads from its database, not from these files.

**Made a mess while testing?** Paste this to put all the data back as it was:

> Reset the backend's data to the original sample data, using the command in
> its README.

## 7. Every time you sit down to work

1. Open **Docker Desktop** and wait for "Engine running".
2. Open Claude Code in your project folder.
3. Paste:
   > Start the backend and my frontend, and give me the link to open.
4. When you're done for the day:
   > Stop the frontend and the backend.

## 8. When something goes wrong

| What you see | What to do |
|---|---|
| "This site can't be reached" at `localhost:8000` | The backend isn't running. Open Docker Desktop, wait for "Engine running", then ask Claude: *"Start the backend."* |
| Your page is blank, or says "Failed to fetch" / "Network error" | Same: check <http://localhost:8000/health> first. If that doesn't say ok, start the backend. |
| A red message like "Member can't borrow..." | **Not a bug.** That's a library rule working. Make sure your screen shows it clearly. |
| The page looks wrong or a button does nothing | Tell Claude exactly what you did and saw: *"On the checkout page I typed LIB100002 and pressed Enter, and nothing happened."* |
| You see a long technical error | Copy it and paste it to Claude: *"I got this error, please fix it and explain what happened."* |
| The data is messed up from testing | Use the reset prompt in section 6. |
| Claude wants to change files in the backend folder | Say no: *"Don't change the backend. Explain the problem so I can tell Abigail."* |
| Something seems wrong in the backend itself | Message Abigail: what you clicked, what you expected, and the exact message you saw. |
| Docker Desktop says WSL is missing or out of date (Windows) | Ask Claude: *"Docker says WSL needs updating. What exactly should I do?"* |

## 9. When the backend is updated

When Abigail says the backend has changed, paste:

> Update the backend: pull the latest version from GitHub and restart it,
> following its README. Then read the Change log at the end of its README
> and tell me if anything affects my screens.

## 10. Tips for working with Claude

- **One thing at a time.** Small requests work much better than "build
  everything".
- **Describe what you see, not how to fix it.** *"The covers are huge and
  push the titles off the screen"* is perfect.
- **Ask it to explain.** *"Explain what you just changed as if I've never
  coded."* That's a fair request, every time.
- **Make it look how you want.** *"Make the colours calmer"*, *"put the
  search box at the top"*, *"use bigger text"*: design is your call.
- **Save often.** After each working screen, ask for a Git commit (end of
  section 5).
- **Undo is possible.** *"That made it worse, go back to the last commit."*

## 11. Working as a pair: splitting the screens between two people

If two of you are building the frontend, split the work by **who uses the
screen**. One of you builds what anyone browsing the library sees; the other
builds what staff use at the desk. Each of you then works on your own files
and doesn't overwrite the other's work.

Decide now who is **Person A** and who is **Person B**. Person A does the
shared setup, so pick whoever is a little more comfortable with computers.

### Who builds what

| | **Person A: browsing** | **Person B: the circulation desk** |
|---|---|---|
| Who uses these screens | Anyone looking for a book, and the library admin | Staff at the desk |
| Screens (numbers from section 7 of API_REFERENCE.md) | 1 Catalog / search, 2 Book detail, 9 Dashboard, 10 Admin pages (books, authors, categories, publishers, staff) | 3 Members and member page, 4 Checkout, 5 Return, 6 Overdue list, 7 Fines, 8 Reservations / hold shelf |
| Prompts from section 5 | 1, 2, 7, and the **dashboard** part of 6 | 3, 4, 5, and the **overdue, fines and reservations** parts of 6 |
| Test examples (section 6) | *The Hunger Games*, *Harry Potter*, searching "harry potter" | Members 58, 259, 147, 95, 78; barcodes LIB100002, LIB101263, LIB101775, LIB103346 |
| Your own folder | `src/pages/browse/` | `src/pages/desk/` |

Person B has more screens, but overdue, fines and reservations are simple
lists. Person A also does the shared setup and the admin forms, so the work
comes out about even.

### Step 1: Person A sets up the shared project (once)

Both of you should first do section 3 (one-time setup) and section 4 (start
the backend) on your own computers. Then **Person A**:

1. Pastes **Prompt 1** from section 5.
2. Then pastes:
   > Now set up the shared parts my teammate and I will both use: a menu
   > with a link for every screen in section 7 of API_REFERENCE.md (show
   > "coming soon" for screens that don't exist yet), the `api()` helper,
   > and one style for the whole app (colours, fonts, buttons). Put my
   > screens in `src/pages/browse/`, and create an empty folder
   > `src/pages/desk/` for my teammate. Then commit everything.
3. Then pastes:
   > Put my frontend folder on GitHub as a new repository, and give me the
   > link. Walk me through any step where I need to sign in or click
   > something.
4. Invites Person B to the repository, so B is allowed to save work there:
   on the repository's GitHub page, click **Settings** → **Collaborators**
   → **Add people**, and type B's GitHub username. (B needs a free GitHub
   account at <https://github.com>.)
5. Sends B the link.

### Step 2: Person B joins

**Person B** accepts the invitation (it arrives by email and on GitHub),
then, in Claude Code in their project folder (next to the backend folder),
pastes:

> Clone my teammate's frontend from <paste the link here> into a folder
> called `frontend`, start it, and give me the link to open. I'm Person B:
> I'll only build screens in `src/pages/desk/`.

**Check it:** the app opens and shows the menu and Person A's catalog page.

### Step 3: build your screens

Use the prompts listed for you in the table above, in that order. **Add this
line to the start of every prompt** (Person A writes `browse`, Person B
writes `desk`):

> Only change files in `src/pages/desk/`. If something outside my folder
> needs changing, tell me what and why instead of doing it.

### Every work session, both of you

1. **Start** with:
   > Get the latest version of the frontend from GitHub first.
2. Build and check one screen.
3. **End** with:
   > Commit my work and push it to GitHub.

Push small and often, after each working screen, not after a week of work.

### The shared files belong to Person A

The menu, the backend connection (`api()` helper) and the styles are shared.
**Only Person A changes them.** If Person B needs something there (for
example a new menu link, or a different button colour), B asks A, and A
asks Claude to change it and pushes.

### Test together once or twice a week

Both of you:

1. Get the latest version from GitHub.
2. Reset the backend's data (the prompt at the end of section 6).
3. Walk through **all** the "Check it" lists in section 5, including the
   other person's screens.

You both have exactly the same test data, so the examples behave the same
on both computers. If one of you sees something different, compare what
you clicked.

### If Claude says there's a "merge conflict"

That means you both changed the same file. It isn't a disaster. Paste:

> Explain this conflict in plain language and fix it so both of our changes
> are kept. Then start the app so I can check both of our screens still work.

Then tell your teammate, so they get the fixed version.

### Suggested timeline

| Week | Person A | Person B |
|---|---|---|
| 1 | Shared setup (steps 1-2 above), catalog, book detail | Join (step 2), then members and member page |
| 2 | Dashboard, admin pages | Checkout, return |
| 3 | Polish the look, help with testing | Overdue, fines, reservations |
| Final days | Full walkthrough together, fix what's left | Same |

If you'd rather split the screen count evenly, move the Dashboard to
Person B. Keeping it with A, though, means one person owns all the "look
things up and edit" pages and the other all the "desk action" pages, which
is easier to keep straight.
