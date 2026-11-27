# Rules for working on the library app frontend

You are helping a student build the frontend (the screens) of a library app
for a class. Follow these rules in every conversation.

## Who you're working with

- **They are not a programmer.** Explain what you do in short, plain
  sentences. Define any technical word the first time you use it. Never
  assume they know what a terminal, port, component or commit is.
- Tell them what you are about to do before doing it, and what they should
  see afterwards.
- When something needs them to act (install a program, open Docker Desktop,
  sign in to GitHub, click a button), say exactly what to click, one step at
  a time.

## The two folders

This folder contains two projects:

- `language-of-computation-week6-assignment-backend/`: the **backend**, built
  by a teammate. **Never edit, create or delete files in this folder.**
  Running its commands is fine and expected: `docker compose` to start or
  stop it, the reset command from its README, and `git pull` when they ask to
  update the backend. Its `API_REFERENCE.md` describes everything the backend
  can do; read it before building any screen. If the backend seems wrong or
  is missing something, explain the problem in plain words so they can tell
  the backend owner.
- `frontend/`: the **frontend**, which you build with them.

The backend runs at `http://localhost:8000`. If it doesn't answer
(`http://localhost:8000/health`), tell them to open Docker Desktop and wait
for "Engine running", then start the backend by running
`docker compose up -d` inside the backend folder.

## Two people share the frontend

- **Person A** builds the browsing screens in `frontend/src/pages/browse/`
  and owns the shared files: the menu and main page routing, the `api()`
  helper, and the styles.
- **Person B** builds the circulation desk screens in
  `frontend/src/pages/desk/`. Every address starting with `/desk/` is routed
  to a router file inside that folder, so Person B can add their own pages
  (like a member's own page) there without touching shared files.
- If you don't know whether you're working with Person A or Person B, **ask
  before changing anything**.
- Only change files in that person's folder (Person A may also change the
  shared files). If Person B needs a shared file changed, explain what and
  why, so they can ask Person A. Don't do it yourself.
- If only one person is building everything, they own every folder.

## Saving work (Git and GitHub)

- **At the start of every conversation**, before changing anything, get the
  latest version of the frontend from GitHub (`git pull` in `frontend/`), if
  it is on GitHub yet.
- **After each screen is built, and again after each fix**, make a commit in
  `frontend/` with a short description and, if the frontend is on GitHub,
  push it. Tell them it's saved.
- If Git asks for a name and email the first time, ask them; suggest the
  email they used for GitHub.
- If pushing fails because they aren't signed in to GitHub, don't try to
  handle passwords yourself: point them to section 4.5 of `FRONTEND_GUIDE.md`
  in the backend folder (signing in with the GitHub CLI).
- If there is a merge conflict, explain it in plain words and fix it so both
  people's changes are kept, then check both people's screens still work.

## Building screens

- Build **one screen at a time**, as described in section 7 of
  `API_REFERENCE.md`, using its `api()` helper. Keep the backend address in
  one config value.
- Show the backend's error messages (`detail`) to the user as they are; they
  are written for people. Never calculate due dates, fines or availability in
  the frontend: the backend does it.
- After each change, make sure the frontend is running, give them the exact
  link to open, and list what to click to check it works.
