# Instructions for GitHub Copilot

Clickwise uses Python 3.13, Django 6.1, SQLite locally, Django templates, and
HTMX. Use the existing app structure and follow the visual guidance in
`documentation.md`.

Run checks with:

```text
python manage.py check
python manage.py test
```

Install project dependencies with `python -m pip install -r requirements.txt`.
Use the temporary SQLite test database created by Django's test runner.

Follow the code style and agent limits in the repository's `AGENTS.md`:
preserve tenant scoping, use CSRF-protected POST requests for mutations, keep
templates accessible, and add focused tests for behavior changes. Do not read
`.env` or `db.sqlite3`, access secrets, delete files, push to `main`, or merge.
Ask before changing migration files or broadening access. A co-author trailer
must name a genuine contributor.
