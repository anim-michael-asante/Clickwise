# Clickwise Progress

Updated: 2026-12-04

## Current focus

Workspace-scoped participant, team, and league management, with database-backed
dashboard summaries.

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

## Remaining

- The team join-code entry flow for participants is not implemented yet.
- Scenario authoring, campaigns, training experiences, and persisted reporting
  remain incomplete.
- Password recovery is still a preview and does not send email.
- Workspace switching and custom 403/404 pages remain pending.

## Validation

- Django system check passes.
- Dashboard and Participants templates load; workspace, participant, and delete
  routes resolve.
- `node --check static/js/dashboard.js` passes.
- `git diff --check` reports no whitespace errors.
- No test data was added. The local database currently has no workspace
  memberships, so league, points, and group controls require creating a
  workspace and attaching participants.
- Earlier progress recorded 9 passing authentication/configuration tests and
  sign-up layout checks at 375px, 768px, 1280px, and 1920px.
