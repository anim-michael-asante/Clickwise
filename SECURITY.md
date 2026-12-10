# Security Policy

Clickwise is built to help people practice recognizing phishing and other
email-based threats. Because the platform handles accounts, learning activity,
and organization data, the trust of participants and the organizations that
invite them matters. We welcome responsible security research that helps keep
Clickwise and its users safe.

## Supported Versions

Only the latest code on `main` is currently supported for security fixes. The
repository has no published release tags or maintained release branches.

| Version or branch | Security support |
| --- | --- |
| `main` (latest revision) | Supported |
| Older commits or snapshots | Not supported |
| Tagged releases | None published |

The repository documents Python 3.13 as its development environment and pins
Django 6.1.3 in `requirements.txt`. No broader Python or Django compatibility
range is currently declared; compatibility outside those documented versions
is not promised.

## Reporting a Vulnerability

**Preferred:** use GitHub's private vulnerability reporting from the
repository's **Security** tab, or visit
<https://github.com/anim-michael-asante/Clickwise/security/advisories/new>.
This route depends on private vulnerability reporting being enabled for the
repository.

**Alternative:** email `<<SECURITY_CONTACT_EMAIL>>`. If a PGP key is available,
its fingerprint will be listed here: `<<PGP_KEY_FINGERPRINT_OR_NONE>>`. Do not
send encrypted material unless the maintainer has published a verified key.

> **Please do not open a public issue, pull request, or discussion for a
> security problem.** Do not include exploit details or sensitive information
> in a public report.

Please include, when available:

- The affected component and URL or endpoint.
- The affected version, commit, or deployment version.
- Reproduction steps and a minimal proof of concept.
- The likely security impact and any prerequisites.
- A suggested fix or mitigation, if you have one.
- Your preferred name for credit, or a request to remain anonymous.

Use synthetic data and accounts you own. Redact passwords, tokens, personal
information, and other secrets from reports and reproduction material.

## What to Expect

The following are response **targets, not guarantees**. Timing may depend on
reproducibility, severity, and maintainer availability.

| Milestone | Target |
| --- | --- |
| Acknowledgement | Within 72 hours |
| Initial triage | Within 7 calendar days |
| Status updates | At least every 14 calendar days while the report is active |
| Coordinated disclosure | Within 90 days by default, coordinated with the reporter |

Target remediation times after triage:

| Severity | Target for a fix or mitigation |
| --- | --- |
| Critical | 7 calendar days |
| High | 30 calendar days |
| Medium | 90 calendar days |
| Low | 180 calendar days |

These are goals rather than service-level commitments. If a target cannot be
met, the maintainer will aim to explain the delay and agree on a safe disclosure
plan with the reporter.

## Severity Classification

Severity is assessed using CVSS v3.1 as a guide, alongside the affected
Clickwise data, required privileges, and practical impact.

| Severity | CVSS v3.1 | Clickwise examples |
| --- | --- | --- |
| Critical | 9.0–10.0 | Broad compromise of the service; unauthenticated control of privileged functionality; large-scale exposure or modification of organization data. |
| High | 7.0–8.9 | Cross-organization data access; unauthorized administrative actions; exposure of answer keys before learners submit answers where it materially undermines training integrity. |
| Medium | 4.0–6.9 | Meaningful but limited data exposure or integrity impact, or an attack requiring additional privileges or user interaction. |
| Low | 0.1–3.9 | Limited security impact or a weakness that provides only a small, constrained advantage. |

The examples are illustrative, not automatic scores. A report's final severity
may differ from its CVSS score based on the actual deployment and impact.

## Scope

In scope:

- Application code and the default configuration in this repository.
- Authentication, session handling, authorization, and organization
  (tenant)-isolation logic.
- Practice rounds, learning labs, answer handling, scoring, and result access.
- Simulated-email rendering, sanitization, lab imports, and the staff/admin
  dashboard.
- Django routes, JSON responses, and HTMX endpoints.
- Dependencies when a vulnerable component has a demonstrated, exploitable
  path in Clickwise.
- PostgreSQL or Celery task code/configuration if it is added to this
  repository. **Neither PostgreSQL nor Celery is configured in the current
  repository.**

Out of scope:

- Social engineering of maintainers or users, physical attacks, or attacks on
  systems without authorization.
- Volumetric denial-of-service or other high-volume testing.
- Automated scanner output without a demonstrated security impact.
- Missing best-practice headers without a concrete impact.
- Vulnerabilities in third-party services themselves.
- Issues requiring a compromised device or an already-compromised
  administrator account.
- Self-XSS that cannot affect another user or privilege boundary.
- Intentionally fictional content in simulated phishing exercises, including
  fake brands, reserved example domains, and inert links.

## Rules of Engagement and Safe Harbour

Research only against your own local Clickwise instance or accounts and data
you own. Do not test a hosted deployment unless you have explicit permission
from its operator.

- Do not access, modify, or destroy another user's data.
- Do not run destructive, disruptive, or high-volume tests.
- Stop testing and report privately as soon as you encounter sensitive data or
  can demonstrate impact.
- Do not publicly disclose a report before a fix or an agreed coordinated
  disclosure date.
- Do not use simulated content to target real people or collect real
  credentials.

The maintainer will not pursue legal action against researchers for good-faith
work that follows this policy. This safe harbour applies only to activity
within these rules and does not authorize testing third-party systems.

## Verified Security Measures

- Django authentication is used; Argon2 is the first configured password
  hasher, with Django password validators enabled.
- Django CSRF middleware protects browser requests; relevant state-changing
  practice and staff views require POST.
- Staff dashboard views check staff access and active workspace-admin
  membership; organization data queries are scoped to the selected membership.
- Global learning-library administration is restricted to Django superusers.
- Login attempts are throttled by Django Axes after five failures, with a
  15-minute cool-off. Sign-up and password-reset requests are limited to five
  and ten attempts per source IP per hour, respectively.
- Production settings require `DEBUG` to be explicitly disabled, a secret key,
  allowed hosts, a shared Redis cache URL, and SMTP configuration.
- Outside debug mode, settings enable HTTPS redirection, secure session and
  CSRF cookies, and one-year HSTS. Session and CSRF cookies are HTTP-only and
  use `SameSite=Lax`.
- Content Security Policy, frame denial, content-type sniffing protection,
  same-origin referrer policy, and a restrictive Permissions Policy are
  configured.
- Lab HTML is sanitized using an allowlist before storage; the simulated
  email is displayed in a sandboxed iframe, and message links are inert.
  Fictional email addresses and URLs are validated against reserved example
  domains.
- Lab answer keys are not included in the participant challenge response;
  scoring is server-side, with a database constraint limiting scored results
  to one per learner and lab. Practice-round correctness is derived
  server-side from the scenario.
- Team join codes are generated randomly and stored as SHA-256 digests.
- Direct dependencies in `requirements.txt` are pinned to specific versions.

## Guidance for Self-Hosters and Deployers

The repository's production settings provide some secure defaults, but
deployment and infrastructure still need to be configured and verified.

- [ ] Set `DJANGO_DEBUG=false` in production.
- [ ] Provide a strong, unique `DJANGO_SECRET_KEY` through the deployment
  secret store; never commit it or reuse it across environments.
- [ ] Set `DJANGO_ALLOWED_HOSTS` to the exact hostnames served by this
  deployment. Configure `CSRF_TRUSTED_ORIGINS` only for trusted origins if the
  deployment requires it; do not use broad wildcards.
- [ ] Terminate HTTPS correctly, configure trusted proxy headers, and verify
  HTTPS redirects, HSTS, and secure cookies in the deployed response.
- [ ] Keep the database and Redis on private networks and require appropriate
  authentication and transport protection. The repository currently
  configures SQLite locally and requires Redis as the production cache;
  PostgreSQL connection settings are not included.
- [ ] Run the application as a dedicated non-root account. If background
  workers are introduced, run them with least privilege as well; Celery is not
  currently configured in this repository.
- [ ] Back up the database and required application data regularly, protect
  backups from unauthorized access, and test restoration.
- [ ] Keep Django and all dependencies updated; review security advisories and
  rebuild deployments after updates.
- [ ] Restrict access to Django admin (`/admin/`) using network controls or an
  identity-aware access layer where practical; require strong administrator
  authentication.
- [ ] Configure SMTP to relay only through an authorized provider and a
  verified sender. The current application uses email for password resets;
  do not configure it as an unrestricted sender for real phishing campaigns.
- [ ] Use Clickwise only for training audiences and organizations that have
  explicitly authorized the activity.

## Responsible Use and Ethics

Clickwise is for authorized security-awareness training only. Using it to run
real phishing campaigns, impersonate real services, or harvest real
credentials is prohibited. Training content should remain fictional and
should not collect secrets or passwords.

## Disclosure and Credit

For confirmed issues, the maintainer will coordinate a fix and disclosure with
the reporter. Depending on the issue and release process, the fix may be
published as a patch release, documented in a GitHub Security Advisory, and
assigned a CVE where appropriate. A changelog note may be added when one is
maintained and publication is safe.

Researchers will be credited with their preferred name and consent. Reporters
may request anonymous credit or no public credit.

### Security Hall of Fame / Acknowledgements

| Reporter | Contribution | Date |
| --- | --- | --- |
|  |  |  |

## Dependency and Automation

The project pins direct dependencies in `requirements.txt` and documents
Django checks and tests. The project documentation also recommends manual
security checks, but they are not configured as automated CI jobs.

**Planned or not verified as enabled:** GitHub private vulnerability reporting,
Dependabot alerts and security updates, CodeQL code scanning, secret scanning
with push protection, `pip-audit`, Bandit, Semgrep, and Gitleaks. Enable and
review these controls in GitHub and CI before relying on them.

## Maintainer Placeholders

Replace these before publishing the policy:

- `<<SECURITY_CONTACT_EMAIL>>`
- `<<PGP_KEY_FINGERPRINT_OR_NONE>>`
- `<<LICENSE_URL_OR_FILE>>` (the repository currently has no license file)

---

- Last updated: 2026-12-10
- License: `<<LICENSE_URL_OR_FILE>>`
- **Train your eye. Catch the phish.**
