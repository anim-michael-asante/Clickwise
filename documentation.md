# Clickwise

## Overview

Clickwise is a planned, web-based phishing-awareness simulation platform for
authorized organizational training. Administrators can prepare internal
campaigns, choose a learning scenario and difficulty, review aggregated
engagement metrics, and share relevant learning resources.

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
| Database | SQLite, configured in Django settings |
| Frontend | Django auth and dashboard templates; CSS/JavaScript under `static/` |
| Fonts | DM Sans, Playfair Display, and dashboard Sora, loaded from Google Fonts |
| Login protection | Django authentication and CSRF middleware; `django-axes` |
| Dependencies | `requirements.txt` |

No separate frontend framework, icon library, or transactional email service
is configured.

## Build Phase Log

- **Current phase:** Django account authentication and frontend-only admin
  dashboard UI; dashboard backend wiring remains deferred until UI approval.
- **Completed:** Django project scaffold and dependency declaration; this
  product brief and initial design palette; functional sign-up, login, and
  logout routes; user/profile creation and session login; sign-up and login
  screens; interactive security-insight carousel, client-side validation,
  password visibility, password-reset preview, and a sample-data dashboard UI
  with responsive navigation, filters, and charts.
- **Not yet implemented:** Dashboard routes and staff authorization, Python
  mock-data context, campaign management, participant simulations, persisted
  reporting, learning resources, and password-reset email delivery.

## Authentication UI

- The root URL sends unauthenticated visitors to `/sign-up/` and shows the
  authenticated home page to signed-in users. `/sign-up/` creates an account,
  `/login/` authenticates users, and `/logout/` ends the session.
  `/forgot-password/` shows the password-reset preview. Django also redirects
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
  It keeps its username/password validation, password visibility, remember-me,
  and password-reset interactions. It also includes the same policy links as
  sign-up. Django Axes limits login failures to five per IP in a rolling
  15-minute window, returning HTTP 429 when locked out. Both auth pages rotate
  their welcome and security tips every 60 seconds, with keyboard-accessible
  progress bars and reduced-motion support. The login
  layout stacks on narrow screens.
- The left panel has a manually controlled, keyboard-accessible carousel of
  Clickwise security insights. The sign-up form validates its fields on the
  client and server, creates a user and profile, and signs the user in.
  Password visibility, inline errors, and an accessible password-strength
  description are supported.
- The forgot-password page validates the email field and explains that no
  recovery email is sent in this preview.
- The admin dashboard UI prototype is in `templates/game/` with styles and
  browser-side sample data under `static/css/` and `static/js/`. Its navigation,
  scenario tabs/search, reporting-period controls, and charts are interactive.
  It is not routed or access-controlled yet; staff authorization and
  server-provided mock data are deferred until the UI is approved.
- Terms and Conditions, Cookies Policy, and Usage Policy links are placeholders
  that explain the policy pages will be added later.
- Sign-up, login, and logout are connected to Django authentication.
  Password recovery remains a UI preview and does not send an email.
- Login POSTs require a valid CSRF token. Django Axes persists failed
  authentication attempts to the database and applies the configured IP-based
  lockout. Run migrations after installing dependencies. IP-based lockout can
  affect multiple users behind a shared network address; production proxy
  configuration must preserve trustworthy client IPs without trusting
  user-supplied forwarding headers.

## Admin Dashboard UI Prototype

- The dashboard is a frontend-only Django-template prototype in
  `templates/game/`, styled by `static/css/app.css` and driven by browser-side
  sample data in `static/js/dashboard.js`.
- The sample UI includes participant/scenario/round/plan cards, scenario tabs
  and search, recent activity, a date-labelled participation line chart, and a
  missed-red-flags donut chart. Search filters scenarios and recent activity;
  period selectors and scenario tabs update their content locally.
- Charts use inline SVG. Icons are inline SVG; no emoji, remote icon script,
  inline script, inline style, or `innerHTML` rendering is used. Interactive
  actions that are not implemented show a toast or a shared Coming Soon view.
- Loading skeletons, zero-value styling, tab-specific empty states, search
  no-results states, chart empty/error states, keyboard focus, disabled styles,
  reduced-motion behavior, and mobile sidebar navigation are included.
- The sidebar becomes an off-canvas drawer below 1024px. Dashboard layout checks
  target 375px, 768px, 1280px, and 1920px.
- Dashboard routing, staff authorization, Python mock-data context, a Lucide
  template tag, and custom 403/404 handling are not part of this UI phase.

## User Flow

### Administrator

1. Sign in with an authorized account.
2. Create a draft campaign and select an approved fictional scenario.
3. Choose an audience the administrator is authorized to train and a difficulty
   level.
4. Review the content, schedule, and privacy settings before launch.
5. View campaign progress and aggregate results, then share follow-up learning
   resources.

### Participant

1. Receive an approved internal training simulation.
2. If they interact with it, record only the relevant event (such as a click or
   simulated submission attempt).
3. Show a clear educational debrief and links to practical learning resources.

Validation errors, unavailable campaign data, loading behavior, and empty
campaign/report states should be explained clearly rather than shown as blank
screens.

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

The authentication screens are Django templates with preview-only form
behavior; the other components remain planned. Every interactive component
should support the shared states below.

| Component | Purpose | Empty/error considerations |
|---|---|---|
| Admin dashboard | Summarize recent and active campaign metrics | Explain when there are no campaigns; show a recoverable message if metrics fail to load |
| Campaign list | Find and manage authorized campaigns | Show a useful first-campaign prompt; preserve filters when possible after errors |
| Campaign editor | Choose scenario, audience, difficulty, and schedule | Identify invalid or missing fields and keep the draft available |
| Scenario preview | Review the training message before launch | Explain when a scenario is unavailable; prevent launch until preview is valid |
| Report view | Review aggregate outcomes and learning recommendations | Explain when results are not ready or no events were recorded |
| Learning resources | Provide follow-up guidance to participants | Show a clear empty state if no resources are assigned |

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
| `/forgot-password/` | Renders the password-reset preview; email delivery is not implemented |

Sign-up and login process credentials through Django authentication. Password
recovery does not process a request or send email.

## API Routes

No application API routes are currently documented or implemented. Define and
document routes only when the backend feature is approved and built.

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
- The current Django settings are a development scaffold; review secret
  management, debug mode, allowed hosts, HTTPS, and production security
  settings before deployment.
- `DJANGO_DEBUG=false`, `DJANGO_SECRET_KEY`, and comma-separated
  `DJANGO_ALLOWED_HOSTS` are required for non-debug deployments. In that mode,
  HTTPS redirects, secure session/CSRF cookies, and HSTS are enabled. Configure
  the TLS-terminating proxy correctly before enabling HTTPS redirects. The
  development secret is generated per process; set `DJANGO_SECRET_KEY` locally
  if a stable key is needed. Use a strong, independently generated production
  key and rotate any key previously used by a deployed instance.

## Design Decisions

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

- The repository currently contains a Django scaffold, not the described
  campaign platform.
- Role-based access, campaign lifecycle, password-reset email delivery,
  analytics, and report export are not implemented.
- The admin dashboard is a frontend-only prototype using browser-side sample
  data. It has no route, staff-only access enforcement, Python mock-data module,
  custom template tag, or custom 403/404 handling yet.
- Font, icon, and component-library choices remain open.
- Production privacy, retention, authorization, and deployment controls must be
  designed and reviewed before launch.
