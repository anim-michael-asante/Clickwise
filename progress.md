# Clickwise Progress

Updated: 2026-12-09

## Current focus

Two participant/admin shells, workspace-scoped participant/team/league
management, and server-backed Email Safety Labs in the participant Learn area.

## Completed

- Implemented Django sign-up, login, and logout flows. Sign-up creates a user
  and profile, including the optional middle name, then signs the user in.
- Added temporary-email rejection and sign-up rate limiting.
- Built responsive sign-up and login screens with inline validation,
  password visibility controls, and a password-strength indicator.
- Added responsive workspace dashboard cards backed by database queries:
  registered non-staff user totals, current-month sign-ups, scenarios, rounds,
  and team league boards.
- Added explicit workspace creation, participant creation, and attachment of
  existing unassigned accounts. User, profile, and workspace membership writes
  are performed together; no sample users or workspace data are seeded.
- Added Teams management: create and rename teams, generate/reset one-time
  join codes stored as SHA-256 digests, and hide a team's league.
- Added all-time and weekly league tables with per-team weekly reset controls.
  Points are derived from correct answers and reset timestamps preserve attempt
  history.
- Replaced the Participants coming-soon page with a workspace participant list.
  First, middle, and last names and email are editable; league and points are
  read-only; team group assignments can be added or removed.
- Added confirmed account deletion. Workspace admins cannot delete an account
  that is also attached to another workspace.
- Added the optional middle name to the Django admin user list and edit form.
- Fixed Participants sidebar navigation and refined the participant table,
  including full-width layout on wide screens and compact accessible action
  icons.
- Updated `documentation.md` to describe current dashboard and participant
  behavior.
- Built a mobile-first participant client with Home, Play, Feedback, Round
  Summary, and League screens using Django templates and self-hosted HTMX.
- Added server-side email content fields and a one-time user/scenario attempt
  constraint. Existing duplicate attempts are retained and marked as legacy
  during migration.
- Added server-selected rounds, server-checked answers, scoring, replay
  protection, a Monday-based weekly team board, and participant team-code join.
  Simulated links are non-navigating spans; the client does not receive the
  scenario classification before answering.
- Added an optional command and five fictional `.example` scenarios. They are
  not loaded automatically, so no sample scenarios or users are added to the
  workspace without an explicit command.
- Applied game migration `0004` to the local database.
- Added Learning Path and Learning Module models and a migration, authenticated
  participant-only routes, and admin tools for authoring and publishing content.
- Added the shared participant top navigation for Home, Learn, Play, and League;
  the admin dashboard keeps its existing sidebar shell.
- Built the responsive dark Learn page with path cards, accessible progress
  rings, instant combined search and filters, empty/error states, mobile nav,
  sample-data indicator, and Clickwise-only shield illustration.
- Added keyboard-friendly account and notification menus, CSRF-protected POST
  logout, reduced-motion handling, and self-hosted CSS/JavaScript.
- Fixed the Learn no-results panel so it remains hidden while cards match, and
  refined the participant practice home with readable dark-mode surfaces, a
  responsive team-code form, and a join-first empty-workspace state.
- Added Email Safety Lab models for fictional email content, inert links,
  attachment metadata, red flags, path steps, per-workspace visibility, and
  replay-safe scored attempts.
- Added 60 balanced fictional `.test`, `.example`, and `.invalid` lab scenarios
  in an opt-in idempotent `load_phishing_labs` command. The fixture is not
  loaded into the local development database.
- Added a mobile-friendly participant lab list and sandboxed email player,
  with inert URL reveal, verdict and flag selection, three server-issued hints,
  feedback, missed-flag explanations, and a cleared-library state.
- Added server-side scoring, hint deductions, one-time lab points, unseen-first
  random selection, and configurable Easy-to-Medium-to-Hard unlock thresholds.
- Integrated lab points into participant totals and workspace league rows;
  added workspace lab completion and points totals to the dashboard.
- Added lab creation, publishing, path/module assignment, sanitized preview,
  answer-key access, draft duplication, JSON import/export, and read-only
  attempt/missed-flag analytics in the Django admin.
- Added security checks for fictional sender/recipient/link domains and
  allow-list HTML sanitization. Self-hosted HTMX runs with eval and script-tag
  processing disabled.

## Remaining

- Admin scenario authoring, campaigns, and persisted reporting remain
  incomplete.
- Learning-module completion tracking, quizzes, and expanded learning content
  remain incomplete.
- The practice client currently awards one point per correct email. Flag-level
  detection choices and scoring are not implemented yet.
- Password recovery is still a preview and does not send email.
- Workspace switching and custom 403/404 pages remain pending.

## Validation

- All 58 Django project tests pass.
- Django system check passes; `makemigrations --check --dry-run` reports no
  model changes pending.
- Migration `game.0004_scenario_content_and_user_unique_attempt` is applied to
  the local database.
- Migration `learn.0002_emaillab_emaillabattachment_emaillablink_and_more` is
  applied to the local database.
- `git diff --check` reports no whitespace errors (only Git line-ending notices).
- Learn routes check authentication and redirect staff to the admin dashboard.
  Lab tests cover answer-key isolation, scoring/replay protection, URL
  validation, tenant visibility, difficulty gates, unseen-first selection,
  fixture balance/idempotency, and admin import/preview.
- The Learn template contains no inline styles or event-handler attributes.
- Responsive CSS defines 1, 2, 3, and 4-column layouts at the requested
  viewport breakpoints; browser-based screenshot checks were not available.
- `node --check static/js/dashboard.js` passes.
- `git diff --check` reports no whitespace errors.
- No scenario fixture was loaded. To load the five practice emails into an
  existing workspace, run `python manage.py load_practice_scenarios <workspace-id>`.
- The 60-lab fixture has not been loaded locally. Run
  `python manage.py load_phishing_labs` only when ready to publish it.
- League and points screens need a workspace with a team and assigned
  participants; regular participants can join using the team's join code.
- Earlier progress recorded 9 passing authentication/configuration tests and
  sign-up layout checks at 375px, 768px, 1280px, and 1920px.
