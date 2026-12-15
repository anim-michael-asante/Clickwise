# Clickwise

## Overview

Clickwise is a web-based phishing-awareness platform for authorized
organizational training. Participants practice with fictional email scenarios
and learning labs; staff manage workspaces, participants, teams, and learning
content through the dashboard and Django admin.

Scenarios may cover themes such as delivery notifications or HR announcements.
They must use fictional identities and controlled training content, not
impersonate real services or collect real credentials. A credential-form
interaction records only that a simulated submission was attempted; entered
values must never be accepted, logged, or stored.

## Tech Stack

| Area | Current project evidence |
|---|---|
| Language | Python 3.13 virtual environment |
| Web framework | Django 6.1.3 |
| Database | SQLite in the current local configuration; PostgreSQL is not configured |
| Frontend | Django templates, HTMX, CSS/JavaScript under `static/` |
| Cache | Local-memory cache in DEBUG; Redis URL required when DEBUG is disabled |
| Fonts | DM Sans, Playfair Display, and dashboard Sora, loaded from Google Fonts |
| Login protection | Django authentication and CSRF middleware; `django-axes` |
| Dependencies | `requirements.txt` |

No separate frontend framework or transactional email service is configured.
Password-reset email uses Django's local console backend in DEBUG and the
configured SMTP backend outside DEBUG.

## Build Phase Log

- **Current phase:** Reports pass 1 is complete: staff route, tenant-scoped
  aggregation services, cache invalidation, and data-backed KPI filters/cards.
  Reports pass 2 is complete: chart APIs and local Chart.js, learner activity,
  leaderboard and at-risk tables, PDF and CSV exports, and a DEBUG-only demo-data command. The local
  database is SQLite; production deployment configuration is still required.
- **Completed:** Django project scaffold and dependency declaration; this
  product brief and initial design palette; functional sign-up, login, and
  logout routes; user/profile creation and session login; sign-up and login
  screens; interactive security-insight carousel, client-side validation,
  password visibility, expiring password-reset workflow, responsive dashboard UI,
  organization-scoped training data schema with database constraints and an
  initial Free plan record, database-backed staff dashboard summaries, and a
  resumable, role-aware first-run onboarding tour; Reports app and route,
  tenant-scoped KPI and chart services with five-minute caching/invalidation,
  HTMX-driven filters/cards/charts, recent activity detail, learner tables,
  PDF and streamed UTF-8-BOM CSV exports, and synthetic demo data.
- **Not yet implemented:** Campaign lifecycle, scenario authoring, and
  path/module completion tracking.

## Database Schema

- `Organization` scopes workspaces. `OrganizationMembership` connects the
  existing Django user to an organization and stores its role; database
  constraints prevent duplicate memberships.
- `Team` belongs to one organization. `TeamMembership` provides a normalized
  many-to-many link between teams and organization memberships.
- `ScenarioCategory` belongs to an organization, while `Scenario` references
  that category and stores its classification and lifecycle status.
- `RedFlag` is a shared taxonomy. `ScenarioRedFlag` associates flags with
  scenarios; `AttemptRedFlag` stores whether each relevant flag was detected.
- `TrainingRound` belongs to an organization membership and persists its ordered
  scenario assignment through `TrainingRoundScenario`. A database constraint
  permits at most one in-progress round per membership. `ScenarioAttempt`
  records each answer and response time. Scenario correctness is derived from
  the answer and scenario classification; average response times, attempt
  counts, scores, and dashboard totals must be calculated from these records,
  not stored as duplicate counters.
- `LabAttempt` stores learning-lab verdicts, scores, completion times, and
  organization scope; `LabFlagOutcome` stores per-attempt red-flag results.
  Reporting aggregates use these existing records. Migration
  `learn.0004_lab_attempt_user_completed_idx` adds a `(user, completed_at)`
  index for period-scoped participant aggregates.
- The migration creates the actual Free plan configuration with a 50-seat
  limit. It does not create sample organizations, participants, teams,
  scenarios, rounds, attempts, or red-flag outcomes.
- Cross-organization references are rejected by model validation. Write forms
  and services must call model validation and scope every query to the
  authorized organization; Django model `save()` does not run `full_clean()`
  automatically.
- Deleting a user removes their memberships and related training history.
  Scenario classifications cannot be changed through validated model forms
  after attempts exist, preserving historical correctness calculations.

## Authentication UI

- The root URL sends unauthenticated visitors to `/sign-up/` and shows the
  authenticated home page to signed-in users. `/sign-up/` creates an account,
  `/login/` authenticates users, and `/logout/` ends the session.
  `/forgot-password/` sends reset instructions without revealing whether an
  address is registered. Reset links expire after one hour and can only be used
  once. Reset requests are rate limited by source IP. Django also redirects
  `/sign-up` to `/sign-up/`.
- Templates load their CSS and JavaScript from the configured project-level
  `static/auth/` directory.
- The sign-up page uses `#067BC2` as the welcome-panel base with `#C7F0BD`
  accents and no insight quote card. Its complete account form remains on the
  right and begins near the top of the panel. Form spacing is compact while
  input and password-toggle targets remain at least 44px tall. At tablet widths
  the form column gets additional space; the layout stacks on small screens.
- The password-reset page uses the blue Clickwise insight-panel design.
- The login page shares the sign-up page's blue and green split-panel design,
  brand placement, and compact form styling, with a welcome message on the left.
  Login accepts a case-insensitive username or a unique email address, with
  password visibility, remember-me, and password-reset interactions. The page
  includes the same policy links as sign-up. Django Axes limits login failures
  to five per IP in a rolling 15-minute window, returning HTTP 429 when locked
  out. Both auth
  pages rotate their welcome and security tips every 60 seconds, with
  keyboard-accessible progress bars and reduced-motion support. The login
  layout stacks on narrow screens.
- Create privileged accounts with Django's interactive
  `python manage.py createsuperuser` command. Enter the password only at its
  hidden prompt; do not put it in source, environment files, command arguments,
  logs, or commits. Login by email works when it uniquely identifies an
  account, even if its username is different. If multiple accounts share that
  email address, use the account's username instead.
- The left panel has a manually controlled, keyboard-accessible carousel of
  Clickwise security insights. The sign-up form validates its fields on the
  client and server, creates a user and profile, and signs the user in.
  Password visibility, inline errors, and an accessible password-strength
  description are supported.
- Password recovery uses Django's password-reset token views, CSRF protection,
  generic confirmation response, and the configured email backend.
- The staff-only dashboard is available at `/dashboard/`. Its summaries,
  scenario list, recent completed rounds, participation chart, and missed-flag
  chart are derived from the signed-in administrator's active organization
  membership. The dashboard does not create organizations or seed sample
  training records; an administrator without an organization sees zero values
  and real empty states.
- Terms and Conditions, Cookies Policy, and Usage Policy links are placeholders
  that explain the policy pages will be added later.
- Sign-up, login, logout, and password recovery use Django authentication.
- Login POSTs require a valid CSRF token. Django Axes persists failed
  authentication attempts to the database and applies the configured IP-based
  lockout. Run migrations after installing dependencies. IP-based lockout can
  affect multiple users behind a shared network address; production proxy
  configuration must preserve trustworthy client IPs without trusting
  user-supplied forwarding headers.

## Admin Dashboard

- The staff-only dashboard is routed at `/dashboard/` and rendered from
  `templates/game/`. Its metric cards remain above the Teams and League Table
  sections. No sample teams, members, scores, or join codes are seeded.
- Dashboard registration totals are rendered from Django user records, excluding
  staff and superuser accounts; monthly sign-ups use the account creation date.
  Scenario, participation, and league data remain scoped to the active admin's
  workspace. A staff member with no workspace can create one from the Teams
  panel; the first active Free plan is assigned and the creator becomes its
  admin.
- Admins can create participant accounts from the Total Users card. The form
  saves the Django user, profile, and active workspace membership together, so
  total and current-month user counts update after the redirect. Passwords are
  hashed by Django and temporary-email addresses are rejected.
- Existing user accounts with no workspace membership can be attached from the
  same card. Accounts already assigned to any workspace are excluded from that
  list.
- The Django admin user list includes each user's optional middle name, read
  from their `UserProfile`; admins can edit or add it on the user form.
- Participants can be deleted from the list after a confirmation. Deleting a
  user permanently removes their account and related training history. A
  workspace admin cannot delete an account that is also attached to another
  workspace.
- The Participants page lists active participants in the selected workspace
  with names, email, team league, and points. When a site superuser has no
  workspace, it lists registered non-staff accounts with workspace data marked
  unavailable. First, middle, last, and email fields can be edited. Points and
  league are calculated read-only values; group checkboxes add or remove team
  membership.
- The `League Created` card counts team league boards in the selected
  workspace. All dashboard counts are queried from persisted database records;
  no sample data is inserted.
- Staff can create and rename teams, generate or reset join codes, and hide a
  team’s league. Join codes are stored as SHA-256 digests and the raw code is
  shown once to the administrator after generation.
- Leaderboard points are derived from submitted answers: each correct answer
  earns one point. The all-time and current-week boards show rank, display name,
  and points. A per-team weekly reset records a timestamp and keeps attempt
  history intact.
- Dashboard tables show real records and empty states only. The participant
  flow for joining a team with a code is not implemented yet.
- When a staff account has no workspace, the dashboard shows the workspace
  setup flow without an empty league-table panel.
- Platform superusers can manage immediate and scheduled site-wide maintenance
  windows at `/maintenance/`. Participants receive notices and a 503 while a
  window is active; operations have audit history and in-app notifications.
- Loading states, inline validation, keyboard focus, disabled styles,
  reduced-motion behavior, and mobile sidebar navigation are included.
- The sidebar becomes an off-canvas drawer below 1024px. Dashboard layout checks
  target 375px, 768px, 1280px, and 1920px.
- The shared Coming Soon page is routed at `/dashboard/sections/<slug>/`.
  Scenario write flows, workspace switching, and custom 403/404 pages remain
  pending.

## User Flow

### Administrator

1. Sign in with an authorized staff account.
2. Create a workspace, manage participants and teams, and set up league boards.
3. Author and publish learning paths, modules, and safe email labs in Django
   admin.
4. Review workspace user, round, and league summaries in the staff dashboard.

### Participant

1. Sign in and join an available workspace team.
2. Start a server-selected practice round or open a published learning lab.
3. Submit an answer and receive server-calculated feedback, an explanation,
   and a safer next step.

Validation errors, unavailable campaign data, loading behavior, and empty
campaign/report states should be explained clearly rather than shown as blank
screens.

### Error and maintenance pages

Django's production error handlers can render the project templates
`400.html`, `403.html`, `404.html`, and `500.html`. The shared design and mascot
are in `templates/errors/base.html` and `static/images/mascot/`. The standalone
`static/maintenance.html` page is available at `/static/maintenance.html` for a
maintenance window or static-host fallback; it offers retry and home actions.
A final catch-all URL renders the branded 404 for unmatched paths in both
development and production, while Django's technical debug pages remain
available for server exceptions in development.

## Planned Capabilities

- Admin-managed campaigns and approved, editable scenario templates.
- Delivery-notice and HR-announcement themes using fictional organizations.
- Difficulty levels that adjust the number and subtlety of training cues,
  without using real brands or collecting secrets.
- Event tracking for message interaction, link clicks, and simulated
  credential-submission attempts. Do not retain typed values.
- A dashboard with aggregate campaign counts, click rate, report rate, and
  simulated-submission-attempt rate.
- Downloadable aggregate reports and role-appropriate learning resources.

Metrics should be used for coaching and program evaluation, not public
leaderboards or punitive individual ranking.

## Component Map

The application uses Django templates for authentication, participant
practice/learning, and the staff dashboard. Interactive components should
support the shared states below.

| Component | Purpose | Empty/error considerations |
|---|---|---|
| Staff dashboard | Workspace metrics, team and league management | Show real zero states; scope every result to the active workspace |
| Participant home | Points, streak, team join, and start round | Explain team joining when the participant has no membership |
| Practice round | Review one fictional email and answer | Show progress, inert link reveal, and server-generated feedback |
| Learn catalog | Browse published paths, modules, and labs | Explain empty catalogs; do not imply untracked path progress |
| Lab player/results | Assess an inbox message and learn from the result | Show selected/correct verdicts, explanation, flags, and safer next step |

**Required interaction states:** `default`, `hover`, `active`, `focus`,
`loading`, `error`, `empty`, and `disabled`. Focus must be visible and keyboard
navigation supported.

## Page Routes

| Path | Behavior |
|---|---|
| `/` | Redirects unauthenticated visitors to sign-up; renders home for signed-in users |
| `/sign-up/` | Creates an account and signs the new user in |
| `/login/` | Authenticates an account |
| `/logout/` | Ends the current session |
| `/forgot-password/` | Accepts a reset request and sends email for eligible accounts with a generic response |
| `/forgot-password/sent/` | Generic confirmation that does not reveal whether an account exists |
| `/reset/<uidb64>/<token>/` | Validates the expiring reset token and accepts a new password |
| `/reset/complete/` | Confirms password change success |
| `/dashboard/` | Requires an authenticated staff user; displays records scoped to an active admin organization membership |
| `/dashboard/sections/<slug>/` | Staff-only shared Coming Soon page for unbuilt sections |
| `/dashboard/practice/` | Authenticated participant practice home |
| `/dashboard/practice/play/` | Participant round screen |
| `/dashboard/practice/league/board/` | Participant team league board |
| `/learn/` | Published learning paths |
| `/learn/modules/` | Published learning modules |
| `/learn/labs/` | Visible active Email Safety Labs |
| `/admin/learn/learningpath/` | Django admin learning-path management |

Sign-up, login, and password recovery process credentials through Django
authentication. Password reset links expire after one hour.

## API Routes

- `GET /admin-panel/reports/` renders the staff-only Reports dashboard and its
  KPI cards, charts, recent learner activity, and tables.
- `GET /admin-panel/reports/kpis/` returns the KPI partial for HTMX filter
  changes.
- `GET /admin-panel/reports/api/accuracy-trend/` returns daily or weekly
  accuracy series for email labs by difficulty and practice-round answers.
- `GET /admin-panel/reports/api/attempts-by-lab/`,
  `/api/missed-flags/`, `/api/outcomes/`,
  `/api/accuracy-by-difficulty/`, and `/api/points-active/` return the
  remaining chart datasets.
- `GET /admin-panel/reports/export.pdf` downloads a PDF of the current filtered
  report, including KPI values, chart summaries and data, recent activity,
  leaderboard, and at-risk users.
- `GET /admin-panel/reports/export.csv` streams the current filtered KPI,
  chart, recent activity, leaderboard, and at-risk data as a UTF-8-BOM CSV file.
- `GET /admin-panel/reports/activity/<kind>/<id>/` displays a staff-only,
  organization-scoped lab, practice answer, or practice-round activity detail.
- `POST /admin-panel/reports/reminders/<user_id>/` validates the participant's
  workspace membership, then returns an explicit 503 because reminders are not
  configured; no message is sent.

## Security Notes

- Limit simulations to explicitly authorized organizations, audiences, and
  campaign windows.
- Never collect, transmit, log, or store real passwords, authentication tokens,
  or other secrets. A simulated submission is an event only.
- Use fictional brands and domains; do not reproduce real organizations'
  branding or send simulations to unapproved external recipients.
- Restrict campaign creation, launch, recipient data, and reports to
  appropriately authorized roles.
- Minimize participant data, use aggregate reporting by default, and define
  retention and deletion rules before collecting identifiable events.
- Provide a participant debrief and learning resources as part of the exercise.
- The Django settings require an explicit secret key, allowed hosts, Redis cache,
  and SMTP configuration when debug mode is disabled. Production deployment
  still requires review of secret storage, TLS termination, and proxy headers.
- Organization membership, unique relationship constraints, and
  organization-scoped model validation provide the initial tenant-isolation
  boundary. Dashboard queries are restricted to an active admin membership,
  and every report query is scoped to accessible organization IDs; schema
  constraints alone do not authorize a user. Superusers can switch among
  organizations. Staff with multiple active organization-admin memberships
  are scoped to the first organization by name.
- `DJANGO_DEBUG=false`, `DJANGO_SECRET_KEY`, and comma-separated
  `DJANGO_ALLOWED_HOSTS` are required for non-debug deployments. In that mode,
  HTTPS redirects, secure session/CSRF cookies, and HSTS are enabled. Configure
  the TLS-terminating proxy correctly before enabling HTTPS redirects. The
  development secret is generated per process; set `DJANGO_SECRET_KEY` locally
  if a stable key is needed. Use a strong, independently generated production
  key and rotate any key previously used by a deployed instance.

### Enforced controls and security scans

- Workspace dashboard participant totals and monthly additions are derived
  from active participant memberships in the selected organization.
- Django admin management of global learning paths, modules, labs, visibility,
  and learner lab results is restricted to superusers. Workspace staff use the
  organization-scoped dashboard for workspace administration.
- Lab email HTML is sanitized before storage and shown in a sandboxed iframe.
  Scores are calculated server-side, and a database uniqueness constraint
  permits only one scored result per user and lab.
- Reports require staff access plus an active organization-admin membership;
  superusers can select an organization. All aggregates are scoped by the
  selected organization IDs, filters are validated against allowed choices,
  and responses use `private, no-store`. KPI and chart caches are keyed by
  organization and filters and invalidated after attempt or flag-outcome saves
  commit. Chart responses contain aggregates only; names appear only in the
  leaderboard and at-risk tables.
- Login throttling uses Django Axes. Password-reset requests use a generic
  response and are rate limited by source IP. Mutating browser requests use
  Django CSRF protection.
- Run `python manage.py check --deploy` with production environment variables,
  `bandit -r accounts config game learn`, `pip-audit -r requirements.txt`,
  and Semgrep with the Django, Python, OWASP Top 10, and secrets rulesets.
  Run gitleaks against both the working tree and Git history. Security tools
  are not runtime dependencies and must be installed in the audit/CI
  environment. Review and triage findings rather than suppressing them blindly.
- No CI security workflow is currently configured. Add the scans above as
  required CI checks before production deployment.

## Design Decisions

### Reports definitions

- Active users are distinct participants who started or completed an Email
  Safety Lab or practice round in the selected period. Labs completed counts
  completed Email Safety Labs. Accuracy includes submitted lab and practice
  answers; weekly points include scored labs and correct practice answers.
- The project has no separate report-phishing action. Phish-report rate is the
  share of phishing Email Labs and practice scenarios correctly identified as
  phishing. Random difficulty means all difficulty levels.
- Period comparisons use an immediately preceding window of the same inclusive
  duration. Report dates use the configured local timezone and the relevant
  start, completion, or answer submission time.
- Practice-round answers are included in mixed accuracy and activity totals
  when difficulty is All or Random; practice scenarios do not have difficulty
  levels. Difficulty-specific charts describe Email Safety Labs.
- In-progress attempts and practice rounds started during the selected period
  appear as “In progress” in the outcomes chart. A recent activity table lists
  lab and practice-round starts, answers, and completions. The models do not
  persist a skipped state, so unfinished activity is not reported as skipped.
- Leaderboard points and accuracy use the selected period. Streak is consecutive
  days with lab or practice activity through today, filtered by selected team
  and difficulty. At-risk users have under 50% period accuracy or no lab or
  practice activity in the last 14 days.
- Chart.js 4.6.3 is served from `static/vendor/` with its MIT license; no CDN is
  used. The chart cards describe their series in text, support reduced motion,
  use explicit category scales for human-readable axes, and are
  destroyed/recreated after HTMX swaps. Sparse trends show latest values, and
  weekly points and active learners use separate charts.
- Demo report records are synthetic and are created only by
  `python manage.py seed_reports_demo` when `DEBUG=true`. Reminders remain
  unavailable because Celery and a report email workflow are not configured.

### Wordmark

Use the lowercase `clickwise` wordmark with Bright Teal Blue for `click` and a
dark, readable green for `wise`. Use white in the colored hero for contrast;
do not use a standalone initial tile.

### Color palette

The project uses three brand colors selected from the supplied palette. Their
blue, red, and green hues create a near-triadic balance: blue anchors the
interface, red provides contrast, and green softens supporting areas. White and
grayscale are functional neutrals, not additional brand colors. Tints and
shades may be derived from these three colors for accessible states.

| Color-theory role | Name | Hex | Usage |
|---|---|---|---|
| Primary | Bright Teal Blue | `#067BC2` | Main actions, links, focus accents, and navigation |
| Secondary | Scarlet Rush | `#D64045` | Errors, warnings, and destructive-action emphasis |
| Tertiary | Tea Green | `#C7F0BD` | Soft highlights and positive-status backgrounds |

Do not use the pale tertiary color for small text, and never rely on color alone
to communicate status. Keep text and surfaces neutral for readability.

### 70–20–10 color balance

- **70% dominant:** pale tints of Bright Teal Blue across the page background
  and story panel.
- **20% supporting:** white form and content surfaces.
- **10% accent:** Tea Green for small decorative highlights and positive
  indicators.

These proportions guide visual emphasis rather than exact pixel coverage.
Scarlet Rush remains reserved for clear error and warning feedback.
The authentication story panel uses a low-contrast dot grid and concentric
rings for a subtle security-themed background.

### Difficulty levels

- **Introductory:** Prominent learning cues and straightforward scenarios.
- **Standard:** A balanced set of cues with moderate ambiguity.
- **Advanced:** Fewer or subtler cues while remaining fictional, safe, and
  appropriate to the approved training audience.

## Responsive Breakpoints

The sign-up and login split layouts stack at 760px and below. Between 761px and
900px, the sign-up form column is widened for readability. Other auth layouts
stack at 1100px and below. The dashboard sidebar becomes an off-canvas drawer
below 1024px; metric cards and dashboard panels reflow for smaller screens.
Initial project-wide design targets:

- 375px: compact mobile layout.
- 768px: tablet layout.
- 1024px: small desktop layout.
- 1280px and wider: full dashboard layout.

Keep key actions usable on narrow screens and provide accessible touch targets.

## Known Limitations

- Report charts, recent activity, leaderboard and at-risk tables, PDF export,
  demo report data,
  and a Celery reminder task are not implemented. Celery is not configured in
  this repository and was not added. Learning-path progress on the detail page
  is calculated from scored lab attempts and visible path steps; it is not a
  separately persisted completion record.
- The admin dashboard supports workspace, participant, and team management but
  does not yet include workspace switching or scenario-authoring screens. No
  sample organizations or training records are seeded; an administrator must
  be assigned an active admin membership before organization data appears.
- The participant Learn page uses Sora and DM Sans from Google Fonts, the
  existing Lucide SVG template tag, and plain Django templates, CSS, and
  JavaScript.
- Production privacy, retention, authorization, and deployment controls must be
  designed and reviewed before launch.

## Participant Shells and Learn Paths

- Staff users continue to use the existing sidebar dashboard. Signed-in
  non-staff users use a shared participant top bar with Home, Learn, Play, and
  League navigation, points and streak indicators, notifications, an account
  menu, and POST-based CSRF-protected logout.
- `/learn/` lists published `LearningPath` records. `/learn/modules/` lists
  published modules, `/learn/path/<slug>/` shows a path's published modules and
  visible labs, and `/learn/path/<path-slug>/module/<module-slug>/` shows a
  published module and its active labs. `/learn/labs/` lists active labs;
  individual lab routes provide a sandboxed inbox and feedback. Learn pages
  require authentication and redirect staff accounts to the dashboard.
- `LearningPath`, `LearningModule`, `EmailLab`, path steps, attempts, links,
  attachments, red flags, and outcomes are database-backed Django models.
  `python manage.py load_phishing_labs` explicitly loads or refreshes the
  fictional built-in Email Safety Labs path, module, and 30 labs: 10 Easy, 10
  Medium, and 10 Hard. The command is idempotent and deactivates legacy excess
  built-in labs without deleting their attempts. Draft paths/modules and
  inactive labs are not shown to players.
- Email lab visibility is limited to active global labs and active labs for the
  participant's organization, less labs hidden for that organization. The
  correct verdict and explanation are rendered only after an answer is
  submitted. Answer correctness and scores are calculated server-side.
- Learning-path detail groups labs by difficulty and derives per-user lab
  completion, earned points, section counts, and the next unfinished unlocked
  lab from `LabAttempt` records. Locked lab titles and categories are omitted
  from the rendered page; the server-side lab view enforces difficulty unlocks.
- Search and difficulty filters combine in the browser. Their data is
  emitted with Django's `json_script` filter; user-facing text remains
  autoescaped and the JavaScript uses `textContent`. The page has no inline
  executable scripts, style attributes, or event-handler attributes.
- The participant Learn shell uses Clickwise colors and Lucide SVGs, with
  mobile navigation and responsive 1, 2, 3, and 4-column card layouts. Quizzes,
  glossary, and Ghana scams tabs are placeholders; profile/settings and footer
  links currently use the shared Coming Soon page.
- Participant navigation points and streak are calculated from the signed-in
  user's saved activity. Path detail calculates progress from the user's scored
  attempts; no separate path or module completion record is persisted. Email
  labs implement easy/medium/hard unlock thresholds and avoid awarding points
  more than once per lab.
- The shared participant stylesheet applies an explicit dark surface and
  readable text colors to practice screens, styles the team-code form, and
  honors `hidden` for the Learn no-results panel so it appears only when the
  combined filters return no paths.

## Onboarding tour

- New user records receive a `TourProgress` record with a version, status,
  current step, and completion timestamp. Existing accounts are not backfilled
  and do not auto-start. Participants and staff accounts receive role-keyed
  steps; the team-code step is omitted after a team join, and the global
  learning-library step is limited to site superusers. There is no separate
  team-manager role in the current application.
- Edit participant and staff step titles, copy, page keys, targets, and optional
  finish actions in `accounts/tour_config.py`. Add a matching `data-tour` value
  to the relevant template element. Keep copy plain text because the controller
  writes it with `textContent`. Conditional steps use the existing `when`
  filters in `tour_steps()`.
- Increment `TOUR_VERSION` in that same module when a changed tour should be
  offered again to existing users. Step state is validated and saved through
  the authenticated, CSRF-protected `POST /tour/update/` HTMX endpoint, scoped
  to the current user and limited to 60 updates per minute. `POST /tour/replay/`
  resets only the signed-in user's tour. Progress resumes after reload and
  navigation; stale updates from another tab are rejected so the user can
  refresh and resume the saved step.
- The controller is `static/js/tour.js`; layout and responsive behavior are in
  `static/css/tour.css`. It uses the bundled HTMX file, local assets, and
  same-origin requests. It handles missing targets, the collapsed participant
  navigation, scroll/resize changes, reduced motion, keyboard focus, and a
  static Home fallback when JavaScript is unavailable.
- Mascot originals are kept in `Mascot/`. To replace the art, leave those
  originals untouched and regenerate the transparent WebP derivatives in
  `static/images/mascot/tour/` at 240px, 357px, and 714px wide. Update the
  `srcset` in `templates/accounts/tour.html` if the aspect ratio changes. The
  current source is one transparent pointing pose, so the tour reuses it with
  subtle reduced-motion-aware movement. No palette or design-token changes are
  needed.
- The persistent “Need a hand? Replay tour” form is in the participant account
  menu and staff sidebar. Profile/settings remain shared Coming Soon pages and
  do not yet have a separate replay control.

## Design Principles

- Keep the documented palette unchanged: Bright Teal Blue is the primary
  action/focus color, Scarlet Rush is reserved for errors and warnings, and Tea
  Green is a supporting positive highlight. Neutral surfaces and readable text
  carry content. Never rely on color alone to communicate a result.
- Use DM Sans for body copy and Sora for participant learning headings. Keep
  spacing, card, badge, and icon patterns consistent with the participant shell.
- Give each screen one clear primary action; group long catalogs and tables;
  disclose message headers and optional hints on demand.
- Use familiar inbox patterns for simulated email. Keep simulated destinations
  non-navigable, and show the real destination only in the safe reveal control.
- Give immediate, visible feedback for answers, saving, errors, and empty
  states. State the chosen and correct answer in text and pair status icons with
  labels.
- Preserve visible keyboard focus, semantic headings/labels, touch targets of
  at least 44px, reduced-motion support, and layouts that work from 360px up.
- Derive progress, scores, unlocks, and tenant visibility from server data;
  never fabricate player progress or expose another organization's records.
