# Frontend Guide: start here

**This guide is for you if you're building the screens of our library app
and you don't have a programming background.** You don't write code.
Claude Code writes it. Your job is to:

1. copy a prompt from this guide and paste it into Claude Code;
2. open the page Claude gives you and tick off the "Check it" list;
3. tell Claude, in your own words, what to change.

Every step says exactly what to paste and what you should see. If what you
see is different, section 9 says what to do.

## Your path

| If... | Do this |
|---|---|
| **Two of you are building the frontend** (our team) | Both of you: read sections 1-3, do sections 4-5. Then each follows your own checklist: **Person A → [STEPS_PERSON_A.md](STEPS_PERSON_A.md)**, **Person B → [STEPS_PERSON_B.md](STEPS_PERSON_B.md)**. |
| You're building it alone | Read sections 1-3, do sections 4-5, then follow section 6. |

Keep this guide open: sections 7-11 (test examples, daily routine,
troubleshooting) are for everyone.

**Contents**

1. [How the pieces fit together](#1-how-the-pieces-fit-together)
2. [Words you'll see](#2-words-youll-see)
3. [How to use Claude Code](#3-how-to-use-claude-code)
4. [One-time setup](#4-one-time-setup)
5. [Start the backend and add the rules file](#5-start-the-backend-and-add-the-rules-file)
6. [Building the screens alone](#6-building-the-screens-alone)
7. [Test examples you can use](#7-test-examples-you-can-use)
8. [Every time you sit down to work](#8-every-time-you-sit-down-to-work)
9. [When something goes wrong](#9-when-something-goes-wrong)
10. [When the backend is updated](#10-when-the-backend-is-updated)
11. [Tips for working with Claude](#11-tips-for-working-with-claude)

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
message. You never program the rules yourself.

## 2. Words you'll see

| Word | What it means |
|---|---|
| **Backend / API** | The part Abigail built. It holds the data and the rules and answers requests. It runs on your own computer, at `http://localhost:8000`. |
| **Frontend** | The part you build: the web pages people click on. |
| **localhost** | "This computer." `http://localhost:8000` is a web page served by your own laptop, not the internet. Only you can see it. |
| **Port** | The number after `localhost:`. The backend uses `8000`; your frontend will use another, like `5173`. Two programs, two numbers. |
| **Docker Desktop** | A program that runs the backend in a sealed box, so it works the same on every computer. It must be open whenever you work. |
| **Git / GitHub** | Git keeps saved versions of your files, like "track changes". GitHub is the website where they're stored and shared. |
| **Clone** | Download a copy of a project from GitHub. |
| **Commit / push** | A commit saves a version of your work; pushing sends it to GitHub so your teammate gets it. Claude does both for you. |
| **Pull** | Get your teammate's latest saved work from GitHub. Claude does this for you too. |
| **Terminal** | A window where commands are typed. Claude runs the commands for you, so you'll rarely need it yourself. |
| **Node.js** | A program your frontend needs to run. You install it once. |
| **React / Vite** | The tools Claude uses to build your web pages. You don't need to learn them. |
| **CLAUDE.md** | A file of rules that Claude reads automatically at the start of every conversation (section 5). |
| **Book vs copy** | A *book* is a title (*The Hunger Games*). A *copy* is one physical book on the shelf, with its own **barcode** (like `LIB100001`). People check out copies. |

## 3. How to use Claude Code

### 3.1 Open Claude Code in your project folder

Claude Code always works inside one folder. **Always open it in your
project folder** (you'll make it in section 4.6, for example
`Documents/library-project`). Never open it inside the backend folder.

- **In the Claude desktop app:** go to Claude Code (the **Code** tab) and
  choose your project folder as the folder to work in.
- **In a terminal instead:** open a terminal in your project folder and
  type `claude`, then press Enter.

### 3.2 Copy a prompt from this guide

Every prompt to paste is in a grey box like this one:

```text
This is an example prompt.
```

On GitHub, move your mouse over the box: a **copy button** (two small
overlapping squares) appears at its top right. Click it, click in Claude's
message box, paste (**Ctrl+V** on Windows, **Cmd+V** on Mac) and press
**Enter**.

If a prompt has words in **[square brackets]**, like
`[paste the link here]`, replace them (brackets too) before you send it.

### 3.3 When Claude asks "Allow?"

Claude often asks permission before it runs a command or changes a file.
**That's normal.**

- **Allow** when it's working inside your project folder: installing,
  starting the app, creating or editing files in `frontend`, saving to
  GitHub.
- **Say no** if it wants to **edit or delete files** in the **backend
  folder**, delete lots of files, or do something you didn't ask for. Then
  type why: *"Don't change the backend."* (Starting, stopping, resetting or
  updating the backend is fine; the guide's prompts ask for that.)
- **Not sure?** Ask: *"What will this do, in plain words?"*

### 3.4 How you know Claude is finished

While working, Claude shows what it's doing. When it's done, it writes a
summary and waits for you. **Don't paste the next prompt until it has
finished**, and do the "Check it" list first.

### 3.5 When Claude asks you a question

Answer in your own words. If you don't know the answer, write: *"I don't
know. Choose the simplest option and tell me why."*

The first time Claude saves your work, Git may ask for your **name and
email**. Give your name and the email you used for GitHub.

### 3.6 Stopping Claude

If it's going in the wrong direction, press the **stop** button (or the
**Esc** key in a terminal), then tell it what you want instead.

### 3.7 Start a fresh conversation for each work session

Long conversations get slow and confused. Start a **new conversation** each
time you sit down to work, or after each finished screen. Claude
automatically re-reads the rules in CLAUDE.md each time, and your work is
saved in files, not in the conversation.

## 4. One-time setup

Do this once. If something is already installed, skip that step.

### 4.1 Claude Code

You already have Claude Code. Make sure you can open it (section 3.1): in
the Claude desktop app, the **Code** tab, where you choose a folder and type
a message.

### 4.2 Install Docker Desktop

- Go to <https://www.docker.com/products/docker-desktop/> and download it.
  - **Mac:** pick the version for your chip. To see which you have, click the
    Apple menu () → **About This Mac**. "Apple M1/M2/M3..." means Apple
    Silicon; "Intel" means Intel.
  - **Windows:** keep **"Use WSL 2"** ticked during installation. If it asks
    to install or update WSL, say yes and restart the computer.
- Open Docker Desktop. Accept the agreement; you can skip signing in.
- **You should see:** the Docker Desktop window saying **"Engine running"**
  (green) at the bottom left.

### 4.3 Install Node.js

- Go to <https://nodejs.org> and download the version marked **LTS**.
- Open the installer and accept all the defaults.

### 4.4 Install Git (Windows only)

- **Windows:** go to <https://git-scm.com/download/win>, download, and
  accept all the defaults.
- **Mac:** nothing to do. If your Mac later asks to install "command line
  developer tools", click **Install**.

### 4.5 GitHub: account and sign-in (if there are two of you)

Your work is shared through GitHub, and your computer must be signed in to
it so Claude can save there. Claude can't type passwords for you, so you do
this part yourself, once.

1. **Make an account:** go to <https://github.com> and sign up. Write down
   your **username**: your teammate needs it.
2. **Install the GitHub CLI** (a small helper program for signing in): go to
   <https://cli.github.com>, click **Download**, open the installer and
   accept all the defaults.
3. **Open a terminal:**
   - **Mac:** press **Cmd+Space**, type `Terminal`, press **Enter**.
   - **Windows:** click **Start**, type `PowerShell`, press **Enter**.
4. Type this and press **Enter**:

   ```text
   gh auth login
   ```

   It asks a few questions. Use the **arrow keys** to choose and **Enter**
   to confirm. (The exact wording may differ a little.)
   - Which GitHub / where you use GitHub → **GitHub.com**
   - Preferred protocol for Git → **HTTPS**
   - Authenticate Git with your GitHub credentials → **Yes**
   - How to authenticate → **Login with a web browser**
5. It shows a **one-time code** (like `ABCD-1234`). Write it down, press
   **Enter**, and your browser opens. Sign in to GitHub if asked, type the
   code, and click **Authorize**.
6. **You should see** in the terminal: "Logged in as" followed by your
   username. You can close the terminal.

### 4.6 Make your project folder

Make a new, empty folder for this project, for example
`Documents/library-project`. Open Claude Code in it (section 3.1).

### 4.7 Ask Claude to check everything

```text
Check whether Docker Desktop is running, whether Git and Node.js are installed on this computer, and whether the GitHub CLI is installed and signed in (run gh auth status). Tell me in plain language what is missing and exactly what I should click to fix it. Don't install anything yourself.
```

**Check it:**

- [ ] Claude says Docker, Git and Node.js are ready (and, if there are two
      of you, that you're signed in to GitHub).
- [ ] If something was missing: install it, then **fully quit Claude Code
      and open it again** (newly installed programs aren't seen until you
      do), and paste the prompt again.

## 5. Start the backend and add the rules file

Make sure Docker Desktop is open, then paste:

```text
Clone https://github.com/ACRuby/language-of-computation-week6-assignment-backend so that it creates a subfolder named language-of-computation-week6-assignment-backend inside this folder. Follow its README.md to start the backend with Docker, and check that http://localhost:8000/health says ok. Then copy the file frontend-starter/CLAUDE.md from the backend folder into this folder (the folder I'm in now, not inside the backend folder). Never change anything inside the backend folder. Explain what you did in plain language.
```

The first time takes a few minutes (Docker downloads what it needs).

**Check it:**

- [ ] Open <http://localhost:8000/health> in your browser. You see
      `{"status":"ok"}`.
- [ ] Open <http://localhost:8000/docs>. You see a page titled
      **Library API** with a long list of coloured bars. That's the
      backend's own instruction page.
- [ ] On that page, click the blue bar **GET /books**, then **Try it out**,
      then the blue **Execute** button. Scroll down: you see text starting
      with `"items"` and *The Hunger Games*. That's the raw answer your
      screens will turn into something nice.
- [ ] Your project folder now contains a folder named
      **language-of-computation-week6-assignment-backend** and, next to it,
      a file named **CLAUDE.md**.

**Now start a new conversation** in the same folder (section 3.7), so Claude
reads the rules in CLAUDE.md. Those rules tell Claude, every time, to
explain things simply, never touch the backend, stay in your own folder,
and save your work to GitHub after each screen.

**Two of you?** Go to your checklist now: Person A →
[STEPS_PERSON_A.md](STEPS_PERSON_A.md), Person B →
[STEPS_PERSON_B.md](STEPS_PERSON_B.md).

## 6. Building the screens alone

*(Two of you? Use your STEPS file instead of this section.)*

Paste one prompt, wait for Claude to finish, then tick the "Check it" list
before moving on. **Don't paste the next prompt until the current screen
works.** If something doesn't match, tell Claude what you saw; it fixes it.
If you run a list of checks a second time, reset the data first (section 7),
because the first run changed it.

### Prompt 1: set up the frontend and the catalog page

```text
I'm building the whole frontend by myself, so I own every folder. Read the file API_REFERENCE.md in the backend folder completely; it describes everything the backend can do, and section 11 has notes for you. Then create my frontend in a new folder called frontend next to the backend folder, using React with Vite. Add a menu with a link for every screen in section 7 of API_REFERENCE.md (show "coming soon" for screens that don't exist yet). Build screen 1 (catalog / search). Start the frontend and give me the link to open. Explain each step in plain language.
```

**Check it:**

- [ ] The page opens (the link usually looks like `http://localhost:5173`).
- [ ] You see a list of books with covers. The first is *The Hunger Games*.
- [ ] Typing `harry potter` in the search box shows Harry Potter books.
- [ ] Ticking "available now" (or similar) changes the list.
- [ ] Going to page 2 shows different books.

### Prompt 2: book detail page

```text
Build screen 2 from section 7 of API_REFERENCE.md: clicking a book in the catalog opens its detail page. Then tell me what to click to check it.
```

**Check it:**

- [ ] Clicking *The Hunger Games* opens a page with its big cover, its
      author (Suzanne Collins), and a list of copies.
- [ ] Its copy, barcode **LIB100001**, shows as **Available**.

### Prompt 3: members

```text
Build screen 3 from section 7 of API_REFERENCE.md: a members list with search, and a member page with their loans, fines, reservations and memberships, and the "can borrow" warning. Then tell me how to check it.
```

**Check it:**

- [ ] Searching `Jonah Adams` finds member **58**. His page says he can
      borrow and has no books out.
- [ ] Member **259, Dorothy Allen** shows a clear warning: "Member status is
      Suspended."
- [ ] Member **95, Hana Adams** shows she owes **$8.00** and has **1**
      overdue book. (Her overdue book's fine grows by $0.25 every day, so
      this number goes up until you reset the data.)

### Prompt 4: checkout desk

```text
Build screen 4 from section 7 of API_REFERENCE.md: the checkout desk, where I pick a member and type a barcode to check a copy out. When I pick a member, show their fee balance and checkout rule, and if they can't check out, show every reason in red and disable checkout (a hard stop with no override, as section 5 of API_REFERENCE.md says). Show the backend's message when it refuses.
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

A refusal with a clear message is **correct**. It means the backend's rules
are working and your screen is showing them.

### Prompt 5: return desk

```text
Build screen 5 from section 7 of API_REFERENCE.md: the return desk, where I type a barcode to check a copy back in. Show any fine, and make a very visible alert when the copy must go on the hold shelf for someone.
```

**Check it:**

- [ ] Barcode **LIB100002** (the one you just checked out) → returned on
      time, no fine.
- [ ] Barcode **LIB101263** (*Shutter Island*, very overdue) → returned with
      a **$10.00** fine. That's the most a fine can be.
- [ ] Barcode **LIB101775** (*Dolores Claiborne*) → an alert to put it on
      the hold shelf for **Olivia Scott**, who reserved it.

### Prompt 6: overdue, fines, reservations and dashboard

```text
Build screens 6, 7, 8 and 9 from section 7 of API_REFERENCE.md: the overdue list, fines (with a Pay button, and supervisor-only Waive and Change amount buttons that ask which supervisor and require a reason), reservations / hold shelf, and a dashboard page with the numbers (keep the catalog as the home page). Make sure the menu links to every screen.
```

**Check it:**

- [ ] The overdue list shows about 80 loans, the most overdue first
      (*Shutter Island* is gone if you returned it). The number grows a
      little each day until you reset the data.
- [ ] On the fines screen, paying part of a fine lowers what is owed.
- [ ] Supervisor override: on *Shutter Island*'s $10.00 fine (from the
      return desk check), choose **Change amount**. With staff **3 (Priya
      Natarajan)** it's refused: she isn't a supervisor. With **2 (Daniel
      Reyes)**, new amount **5.00** and a reason → the fine is now $5.00,
      marked as changed by a supervisor, and the reason shows in its
      history. Leaving the reason empty is refused.
- [ ] The hold shelf shows **LIB103346** (*Zealot*) waiting for **Nora
      Thomas (member 78)**.
- [ ] Checking out **LIB103346** to member **58** is refused ("held for
      another member"), but checking it out to member **78** works.
- [ ] The dashboard shows 10,000 books and 300 members.

### Prompt 6b: books 90+ days overdue (return and pay, or buy)

```text
Build the long-overdue part of section 7 of API_REFERENCE.md: on the member page and the overdue list, highlight loans 90 or more days overdue and give each a "Buy this book" button that shows the price (the copy's replacement cost) and calls POST /loans/{loan_id}/purchase (section 6.10). Add a Purchases tab on the member page, and list unpaid purchases on the fines screen, each with a Pay button.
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

### Prompt 7 (optional): admin screens

```text
Build screen 10 from section 7 of API_REFERENCE.md: simple pages to add and edit books, authors, categories, publishers and staff.
```

### After every screen

```text
Commit my work in the frontend folder with a short description of what works now.
```

## 7. Test examples you can use

Everyone gets **the same fake data**, so these examples work on every
computer. (Only the dates move, so there are always some books due and some
overdue.)

| What | Example |
|---|---|
| A member who can borrow, no books out | **58, Jonah Adams** |
| A suspended member | **259, Dorothy Allen** |
| A member whose membership expired | **27, Emma Adams** |
| A member with 5 books out who owes under $20 (no limit) | **147, Noah Jackson** (owes $9.50) |
| A member with an overdue book and a fine | **95, Hana Adams** ($8.00; grows daily) |
| Owes $20-$25 with books out (one at a time: refused) | **52, Isabella Carter** ($23.98, 2 books out) |
| Owes $20-$25 with nothing out (one book allowed) | **250, Evelyn Carter** ($20.80) |
| Owes over $25 (checkout blocked) | **43, Jonah Mitchell** ($39.24) |
| Has a book 90+ days overdue (checkout blocked) | **164, Liam Chen** (LIB111768), **114, Jonah Roberts** (LIB103718, $24.99 to buy), **245, Elijah Harris** (LIB115845) |
| Copies on the shelf | **LIB100001** *The Hunger Games*, **LIB100002** *Harry Potter and the Sorcerer's Stone*, **LIB100003** *Twilight*, **LIB100004** *To Kill a Mockingbird*, **LIB100005** *The Great Gatsby* |
| A very overdue copy | **LIB101263** *Shutter Island* |
| A copy that people are waiting for | **LIB101775** *Dolores Claiborne* (Olivia Scott is first in line) |
| A copy on the hold shelf | **LIB103346** *Zealot*, held for **78, Nora Thomas** |
| A lost copy / a damaged copy | **LIB100026** / **LIB101432** |
| Staff | **1** Margaret Okafor and **2** Daniel Reyes (both **supervisors**: may override fees), **3** Priya Natarajan, **4** Tom Becker, **5** Lucy Hammond; **6** Victor Salas has left (Inactive) |

**Want to see all of it?** The fake data is in the backend folder under
`data/sample/`, one file per kind of thing (`members.csv`,
`book_copies.csv`, `loans.csv`...). Double-click a file to open it in Excel
or Numbers. **Look, but don't edit.** The app reads from its database, not
from these files.

**Made a mess while testing, or checks no longer match?** Put all the data
back as it was:

```text
Reset the backend's data to the original sample data, using the command in its README.
```

## 8. Every time you sit down to work

1. Open **Docker Desktop** and wait for "Engine running".
2. Open Claude Code in your project folder and start a **new conversation**.
3. Paste:

```text
Start the backend and my frontend. Get the latest version of the frontend from GitHub first, if it's on GitHub. Then give me the link to open.
```

4. Do your next step.
5. When you're done for the day, paste:

```text
Save my work to GitHub, then stop the frontend and the backend.
```

## 9. When something goes wrong

| What you see | What to do |
|---|---|
| "This site can't be reached" at `localhost:8000` | The backend isn't running. Open Docker Desktop, wait for "Engine running", then ask Claude: *"Start the backend."* |
| "This site can't be reached" at your frontend's link (like `localhost:5173`) | The frontend stops when you close Claude Code or start a new conversation. Ask Claude: *"Start my frontend and give me the link."* |
| Claude says it can't push to GitHub, or asks for a password | Your computer isn't signed in to GitHub. Do section 4.5 (steps 3-6), then ask Claude: *"Try saving to GitHub again."* |
| Your page is blank, or says "Failed to fetch" / "Network error" | Check <http://localhost:8000/health> first. If that doesn't say ok, start the backend (row above). |
| A red message like "Member can't borrow..." | **Not a bug.** That's a library rule working. Make sure your screen shows it clearly. |
| The page looks wrong or a button does nothing | Tell Claude exactly what you did and saw: *"On the checkout page I typed LIB100002 and pressed Enter, and nothing happened."* |
| A long technical error appears | Copy it and paste it to Claude: *"I got this error. Please fix it and explain what happened."* |
| A "Check it" item doesn't match (wrong number, member can't borrow) | The data may have changed from testing. Use the reset prompt in section 7, then check again. |
| Claude can't find the backend folder or CLAUDE.md | Claude Code is open in the wrong folder. Open it in your project folder (section 3.1). |
| Claude asks whether you're Person A or Person B | Answer it. The rules make it ask, so it doesn't touch your teammate's work. |
| Claude wants to change files in the backend folder, or in your teammate's folder | Say no: *"Don't change that. Explain the problem so I can tell my teammate or Abigail."* |
| Claude says there's a "merge conflict" | Paste: *"Explain this conflict in plain language and fix it so both of our changes are kept. Then start the app so I can check both of our screens."* Then tell your teammate. |
| Something seems wrong in the backend itself | Message Abigail: what you clicked, what you expected, and the exact message you saw. |
| Docker Desktop says WSL is missing or out of date (Windows) | Ask Claude: *"Docker says WSL needs updating. What exactly should I do?"* |
| You're lost | Paste: *"I'm lost. Look at my project and tell me in plain language where I am and what my next step is in the guide."* |

## 10. When the backend is updated

When Abigail says the backend has changed, paste:

```text
Update the backend: pull the latest version from GitHub and restart it, following its README. Then read the Change log at the end of its README and tell me if anything affects my screens.
```

## 11. Tips for working with Claude

- **One thing at a time.** Small requests work much better than "build
  everything".
- **Describe what you see, not how to fix it.** *"The covers are huge and
  push the titles off the screen"* is perfect.
- **Ask it to explain.** *"Explain what you just changed as if I've never
  coded."* That's a fair request, every time.
- **Make it look how you want.** *"Make the colours calmer"*, *"put the
  search box at the top"*, *"use bigger text"*: design is your call.
- **Undo is possible.** *"That made it worse. Go back to the last saved
  version."*
