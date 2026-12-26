# Clickwise agent instructions

## Project

Clickwise is a Django 6.1 application using Python 3.13, SQLite for local
development, Django templates, and HTMX. Front-end assets are plain HTML, CSS,
and JavaScript. Follow the design notes in `documentation.md` and the existing
patterns in the relevant Django app.

## Commands

- Install dependencies: `python -m pip install -r requirements.txt`
- Run the app: `python manage.py runserver`
- Run Django checks: `python manage.py check`
- Run all tests: `python manage.py test`
- Apply migrations locally: `python manage.py migrate`

The test suite uses Django's temporary SQLite test database. Do not point tests
at a production or personal database.

## Code style

- Follow the surrounding code style and use four spaces for Python indentation.
- Keep views thin; put reusable domain behavior in the app's existing service
  modules.
- Scope staff queries and mutations to the caller's authorized organization.
- Keep templates accessible and use Django autoescaping. Keep HTMX mutations
  behind the existing CSRF-protected POST patterns.
- Add focused tests for behavior changes and keep fixtures and generated data
  fictional.
- Avoid new dependencies unless the task needs them and the pull request
  explains why.

## Agent limits and workflow

- Work on one issue per branch and open one pull request that closes that issue.
- One agent writes; the other reviews. The maintainer performs the final review
  and merge.
- Do not merge pull requests or push to `main`.
- Do not access, print, copy, or commit secrets. Never open `.env` or
  `db.sqlite3`; use `.env.example` and synthetic data instead.
- Do not delete files.
- Do not edit applied migrations without the maintainer's approval. Ask before
  changing any migration file.
- Do not make empty commits or add fake `Co-authored-by` trailers. Include a
  co-author trailer only when that person genuinely contributed to the commit.
- Ask before broadening repository or external-service access.
