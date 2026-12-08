# Security Policy

## Supported Versions

Clickwise has no published release or maintenance branches yet. Security fixes
are made against the latest code on the default branch.

| Version | Supported |
| --- | --- |
| Latest default-branch revision | Yes |
| Older commits or unreleased snapshots | No |

## Reporting a Vulnerability

Please report suspected vulnerabilities privately through the repository's
**Security** tab using **Report a vulnerability** (a GitHub private vulnerability
report or security advisory). Do not open a public issue or pull request with
exploit details.

If private reporting is unavailable, open an issue asking the maintainers for a
private reporting channel. Do not include vulnerability details, proof-of-
concepts, personal data, or other sensitive information in that issue.

Reports are most useful when they include the affected URL or component,
commit or deployment version, impact, and concise reproduction steps. Use test
accounts and synthetic data; redact credentials, session tokens, and personal
information. Please do not access, modify, or delete other users' data, disrupt
the service, or continue testing beyond what is needed to demonstrate the
issue.

We aim to acknowledge reports within **5 business days** and provide an initial
triage update within **10 business days**. We will share whether the report is
accepted, needs more information, or is declined, and provide updates when
there is meaningful progress. For accepted reports, we will work on a fix and
coordinate disclosure with the reporter. For declined reports, we will explain
why when possible. Please allow maintainers a reasonable opportunity to fix an
issue before public disclosure.

## Scope

Clickwise is a Django application for phishing-awareness training. Reports are
in scope when they could compromise the application, its users, or the
confidentiality or integrity of its data. Examples include:

- Authentication or authorization bypass, account takeover, session theft, or
  insecure password-reset flows.
- Broken access control, including IDOR-style access to another user's,
  team's, or league's data.
- SQL or other injection, cross-site scripting (including stored or
  DOM-based XSS), cross-site request forgery, or unsafe rendering of scenario
  content.
- Server-side request forgery, unsafe redirects, clickjacking, or security
  header and cookie misconfiguration with a concrete security impact.
- Brute-force or credential-stuffing weaknesses, abuse of signup or other
  security-sensitive limits, or denial of service with a practical impact.
- Exposure of credentials, session data, personal information, database
  contents, or production configuration through the app or its deployment.
- Vulnerable dependencies, compromised build or release paths, or other
  software-supply-chain issues that affect Clickwise.
- Unsafe handling of uploaded or imported content, if applicable to the
  affected deployment.

The training scenarios are simulated phishing material. Do not use Clickwise
or a vulnerability report to send deceptive messages to real people or
organizations.

## Out of Scope

- Findings that require access to another person's account or data without
  their consent.
- Reports based only on missing best-practice headers, version banners, or
  theoretical weaknesses without a demonstrated security impact.
- Social engineering, phishing campaigns, physical attacks, and denial-of-
  service testing against systems or users.
- Vulnerabilities in third-party services that do not affect Clickwise.

Please test only systems you own or have explicit permission to assess. We
welcome good-faith, non-disruptive research and ask researchers to stop and
report a finding once they have demonstrated its impact.
