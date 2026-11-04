# Seat Freak

CS4604 team project: a ticket-booking system for movies, concerts, and sports events.

## Getting started

1. Request access to this private repository and the team GitHub Project board.
2. Clone the repository:

   ```bash
   git clone https://github.com/adissass/seat-freak.git
   cd seat-freak
   ```

3. Install Git and PostgreSQL locally. The app-specific setup instructions will be added once the frontend and backend frameworks are selected in [Issue #1](https://github.com/adissass/seat-freak/issues/1).
4. Do not commit passwords, API keys, or local `.env` files.

**Current status:** PostgreSQL is selected. Frontend and backend frameworks are not final yet, so there is no application to run.

## How we use the project board

Use the **Seat Freak** GitHub Project board to track work:

- **To Do:** Available work; claim an issue and assign yourself before starting.
- **In Progress:** You are working on the issue, including any pull-request review.
- **Done:** The work has been reviewed and merged into `main`.

Keep the issue updated if you are blocked. Don't move an issue to Done just because you opened a pull request.

## Development workflow

1. Choose or create a GitHub Issue. Make sure it is assigned to you.
2. Start from the latest `main`:

   ```bash
   git switch main
   git pull origin main
   git switch -c feature/issue-4-event-search
   ```

   Replace the branch name with your issue number and a short description. Use `fix/` for bug fixes and `docs/` for documentation changes.

3. Make a focused change, commit, and push your branch:

   ```bash
   git add .
   git commit -m "feat: add event search"
   git push -u origin feature/issue-4-event-search
   ```

4. Open a pull request into `main`. In the description, include `Closes #4` (replace 4 with the issue number), explain what changed, and describe how you tested it.
5. Ask at least one teammate to review. Address any comments, then merge the PR.
6. Update your local `main` before starting another task:

   ```bash
   git switch main
   git pull origin main
   ```

**Team conventions:** Do not push work directly to `main`. Keep branches and PRs small. Communicate changes affecting shared database tables or APIs before merging. Prefer clear commit subjects such as `feat:`, `fix:`, `docs:`, or `chore:`.

## Documentation and database work

Our existing CS4604 conceptual and logical database design is the starting point for implementation. Add approved design references to `docs/design/` when ready.

- `database/migrations/`: numbered SQL migrations for schema changes.
- `database/seeds/`: scripts or files for reproducible test data.

PostgreSQL credentials and API keys belong in untracked local environment files, not in Git.

## Team setup checklist

- [ ] Join the repository and GitHub Project
- [ ] Read this README
- [ ] Review the [existing issues](https://github.com/adissass/seat-freak/issues)
- [ ] Agree on the frontend and backend stack ([Issue #1](https://github.com/adissass/seat-freak/issues/1))
