# Person A: your steps, from start to finish

**You build:** the browsing screens (catalog, book detail, dashboard, admin
pages) and the shared setup that both of you use.
**Your teammate (Person B) builds:** the circulation desk screens.

Work down this page in order. Paste each grey box into Claude Code (copy
button at the box's top right), wait for Claude to finish, then tick the
"Check it" boxes before moving on. Stuck? See section 9 of
[FRONTEND_GUIDE.md](FRONTEND_GUIDE.md).

## Before you start

- [ ] I've read sections 1-3 of [FRONTEND_GUIDE.md](FRONTEND_GUIDE.md).
- [ ] I've done sections 4 and 5 (setup, backend running, CLAUDE.md copied).
- [ ] My computer is signed in to GitHub (guide section 4.5).
- [ ] I've started a **new conversation** in my project folder.
- [ ] I know Person B's **GitHub username** (ask them).

Steps A1 to A3 take about an hour. Person B is waiting for step A3, so do
them first, in one sitting if you can.

---

## Step A1: create the shared project

```text
I'm Person A. Read the file API_REFERENCE.md in the backend folder completely; it describes everything the backend can do, and section 11 has notes for you. Then create the frontend in a new folder called frontend next to the backend folder, using React with Vite, and set up the parts my teammate and I will share: (1) the api() helper from section 8 of API_REFERENCE.md, with the backend address in one config value; (2) one style for the whole app, with calm colours, readable fonts and clear buttons; (3) a menu with a link to every screen in section 7 of API_REFERENCE.md; (4) a placeholder page saying "Coming soon" for every screen, already linked from the menu: screens 1, 2, 9 and 10 in frontend/src/pages/browse/ (mine), and screens 3, 4, 5, 6, 7 and 8 in frontend/src/pages/desk/ (my teammate's); (5) send every address that starts with /desk/ to a router file inside frontend/src/pages/desk/, so my teammate can add their own pages there (like a member's own page) without changing shared files. My teammate will only edit files in frontend/src/pages/desk/, so their screens must work without changing any file outside that folder. Install now every package both of us will need, including the page router. Keep the catalog (screen 1) as the home page. Then start the frontend, give me the link to open, and commit everything.
```

**Check it:**

- [ ] The link opens a page (it usually looks like `http://localhost:5173`).
- [ ] There's a menu with a link for every screen.
- [ ] Clicking each link shows "Coming soon".

## Step A2: put the project on GitHub

First make an empty repository (a project space) on GitHub:

1. Go to <https://github.com> and sign in.
2. Click the **+** at the top right, then **New repository**.
3. **Repository name:** `language-of-computation-week6-assignment-frontend`
4. Choose **Public**.
5. Leave **"Add a README file"** unticked (the repository must be empty).
6. Click **Create repository**.
7. Copy the page's address from your browser's address bar. It looks like
   `https://github.com/YOUR-USERNAME/language-of-computation-week6-assignment-frontend`.

Then paste this into Claude, **replacing the part in square brackets with
that address**:

```text
I'm Person A. Push my frontend folder to the empty GitHub repository at this address, and tell me when it's done. If I need to sign in, tell me exactly what to do. The address: [paste the repository address here]
```

**Check it:**

- [ ] Reload the repository page on GitHub: it now lists your frontend's
      files.
- [ ] If Claude says you need to sign in: do section 4.5 of the guide
      (steps 3-6), then ask Claude *"Try pushing again."*

## Step A3: invite Person B

On your repository's GitHub page:

1. Click **Settings** (top of the page, right side).
2. In the left menu, click **Collaborators**. GitHub may ask for your
   password.
3. Click **Add people**, type Person B's GitHub username, pick them, and
   click the green button to add them.
4. Send Person B this message (copy it, then replace the square brackets
   with your repository address):

```text
I've invited you to our frontend on GitHub. Accept the invitation from your email (step B1), then do step B2 with this link: [paste the repository address here]
```

**Check it:**

- [ ] Person B appears under Collaborators (as "Pending invite" until they
      accept).

From now on, you and Person B work at the same time.

## Step A4: catalog page (screen 1)

```text
I'm Person A. Build screen 1 from section 7 of API_REFERENCE.md (catalog / search) in frontend/src/pages/browse/, replacing its "Coming soon" page. Then give me the link and tell me what to click to check it. Commit and push it as well.
```

**Check it:**

- [ ] You see a list of books with covers. The first is *The Hunger Games*.
- [ ] Typing `harry potter` in the search box shows Harry Potter books.
- [ ] Ticking "available now" (or similar) changes the list.
- [ ] Going to page 2 shows different books.
- [ ] Claude says your work is saved (committed and pushed).

Something doesn't match? Tell Claude what you saw; it fixes it and saves
again.

## Step A5: book detail page (screen 2)

```text
I'm Person A. Build screen 2 from section 7 of API_REFERENCE.md in frontend/src/pages/browse/: clicking a book in the catalog opens its detail page. Then tell me what to click to check it. Commit and push it as well.
```

**Check it:**

- [ ] Clicking *The Hunger Games* opens a page with its big cover, its
      author (Suzanne Collins), and a list of copies.
- [ ] Its copy, barcode **LIB100001**, shows as **Available**.
- [ ] Claude says your work is saved.

Something doesn't match? Tell Claude what you saw; it fixes it and saves
again.

## Step A6: dashboard (screen 9)

```text
I'm Person A. Build screen 9 from section 7 of API_REFERENCE.md in frontend/src/pages/browse/: a dashboard page with the library's numbers, each linking to the screen it's about (keep the catalog as the home page). Then tell me what to click to check it. Commit and push it as well.
```

**Check it:**

- [ ] The dashboard shows **10,000** books and **300** members.
- [ ] It shows how many loans are out and overdue, and unpaid fines.
- [ ] Claude says your work is saved.

Something doesn't match? Tell Claude what you saw; it fixes it and saves
again.

## Step A7: admin pages (screen 10)

```text
I'm Person A. Build screen 10 from section 7 of API_REFERENCE.md in frontend/src/pages/browse/: simple pages to list, add and edit books, authors, categories, publishers and staff. Build them one at a time and show me each before moving on. Commit and push it as well.
```

**Check it:**

- [ ] You can add an author named **Test Author**, and find them by
      searching.
- [ ] You can add a book called **My Test Book** by Test Author, and it
      appears when you search the catalog for "My Test Book".
- [ ] The staff page lists the 6 staff; **Victor Salas** shows as Inactive.
- [ ] Claude says your work is saved.

Something doesn't match? Tell Claude what you saw; it fixes it and saves
again.

When you're done testing, put the data back with the reset prompt in
section 7 of the guide. Do the same before running these checks again
(Test Author already exists after the first run).

## Step A8: test everything together

See [Testing together](#testing-together) below.

---

## Every work session

1. Open **Docker Desktop** and wait for "Engine running".
2. Open Claude Code in your project folder and start a **new
   conversation**.
3. Paste:

```text
I'm Person A. Start the backend and my frontend. Get the latest version of the frontend from GitHub first. Then give me the link to open.
```

4. Do your next step on this page.
5. When you're done for the day:

```text
Save my work to GitHub, then stop the frontend and the backend.
```

## If Person B asks you to change a shared file

You own the menu, the `api()` helper and the styles. If Person B needs a
change there (for example a new menu link, or a different button colour),
paste:

```text
I'm Person A. My teammate needs this change to a shared file: <describe what they asked for>. Make it, check that both of our screens still work, then commit and push. Tell me when it's done so I can let them know.
```

Then tell Person B it's done, so they get the latest version.

## Testing together

Do this once both of you have a few screens working, and again at the end.

1. Both of you start a new conversation and paste your "Every work
   session" prompt, so you both have the latest version.
2. Both of you reset the data:

```text
Reset the backend's data to the original sample data, using the command in its README.
```

3. Each of you, on your own computer, goes through **all** the "Check it"
   lists: Person A's (steps A4 to A7 on this page) and Person B's (steps B3
   to B6 in [STEPS_PERSON_B.md](STEPS_PERSON_B.md)).
4. If something doesn't match, tell each other. The person who owns that
   screen asks Claude to fix it.

## You're done when

- [ ] All your "Check it" boxes are ticked.
- [ ] Person B's are too, on both computers.
- [ ] Your latest work is on GitHub.
