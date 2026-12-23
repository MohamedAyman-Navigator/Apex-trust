# ApexTrust Bank — Online Banking Portal

**Software Security / Secure Web Development** · Windows · Python 3 · Flask · SQLite

As Company Manager at this fictional bank, I asked our team to build the same banking service twice. The first draft records our starting point. The hardened edition shows how we protect account access, customer records and the integrity of a payment.

[Management report](docs/PROJECT_DOCUMENTATION.md) · [Seven-minute demo](docs/DEMO_CHECKLIST.md) · [PowerPoint](docs/ApexTrust_Bank_Security_Presentation.pptx) · [Slide notes](docs/PRESENTATION_SLIDES.md)

![ApexTrust Bank’s local portal with its sign-in and account opening actions](docs/media/welcome.png)

| Edition | Local address | Purpose |
| --- | --- | --- |
| `v1-baseline` | [http://127.0.0.1:5000](http://127.0.0.1:5000) | HTTP prototype for an isolated code review. Stores demo passwords in plain text. |
| `v2-secure` | [https://127.0.0.1:8443](https://127.0.0.1:8443) | HTTPS classroom release with two-factor sign-in, ownership checks, audit events and atomic payments. |

**Use fictional data only.** I approve this project for a local classroom demonstration. Never publish the prototype, bind either service to a network interface, reuse a real password or connect the application to real deposits.

## Start on Windows

Use Windows PowerShell or PowerShell 7, Python 3.12 or later and a working package index for the initial dependency installation. We verified Python 3.12.8. No separate database service is required. All commands below assume the repository is in `E:\Sec`.

### 1. Prepare once

```powershell
Set-Location E:\Sec
.\scripts\setup.ps1
```

Setup creates `.venv`, installs the pinned packages, checks dependencies, writes independent random keys to `.env`, generates the local certificate and seeds both SQLite files. A repeat run preserves existing ledgers and keys. It renews the local certificate when no more than seven days remain. No activation step or firewall change is required.

### 2. Start the hardened portal

```powershell
Set-Location E:\Sec
.\scripts\run_secure.ps1 -DemoOtpConsole
```

Open [https://127.0.0.1:8443](https://127.0.0.1:8443). The certificate is self-signed for this exact IP, so the browser may display a trust warning. Compare the SHA-256 certificate fingerprint using the [local certificate guide](certs/README.md). Keep normal certificate checks enabled. The supplied checker trusts only the project certificate for this connection.

The optional switch sets `DEMO_OTP_CONSOLE=1` for the server process. After a correct password, the **Verify your identity** page triggers a six-digit code in that terminal. Enter it before the next 30-second boundary. Use **Refresh code** for a fresh console reading. A code that has already worked cannot sign in a second time within the same interval. Keep the console and all secrets out of recordings.

Running `.\scripts\run_secure.ps1` without the switch leaves console output disabled by default. New customers can use the private setup key displayed once at registration with a time-based authenticator. The four seeded keys are generated locally, so the class uses the console switch for those accounts.

### 3. Open the prototype in a second terminal

```powershell
Set-Location E:\Sec
.\scripts\run_baseline.ps1
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in a separate browser profile. Both services share the same IP. Separate profiles also let a customer and staff member stay signed in at once. Press Ctrl+C in each terminal to stop the corresponding listener.

<details>
<summary>Direct Python commands for workstations where PowerShell scripts are restricted</summary>

Run the following from `E:\Sec`. Create the virtual environment once. The setup helpers preserve existing demo databases.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\bootstrap.py
.\.venv\Scripts\python.exe v1-baseline\seed.py
.\.venv\Scripts\python.exe v2-secure\seed.py
```

Start HTTPS in its own private terminal.

```powershell
$env:DEMO_OTP_CONSOLE = '1'
.\.venv\Scripts\python.exe v2-secure\app.py
```

Use `.\.venv\Scripts\python.exe v1-baseline\app.py` in another terminal for the prototype. Close the demo terminal when finished.

</details>

## Fictional test credentials

| Role | Email | v1 password | v2 password | Account | Starting USD |
| --- | --- | --- | --- | --- | ---: |
| Admin | `admin@apextrust.local` | `admin-demo` | `Cedar!Vault73North` | Staff only | — |
| Customer | `alice@apextrust.local` | `alice-demo` | `River!Cobalt27Sky` | `1000204820` | $12,480.50 |
| Customer | `bob@apextrust.local` | `bob-demo` | `Meadow#Transit84Pine` | `1000207316` | $8,675.25 |
| Customer | `charlie@apextrust.local` | `charlie-demo` | `Harbor%Summit96Blue` | `1000209624` | $23,400.00 |

Each database starts with **$44,555.75** in total deposits, 21 transaction entries and three support notes. The seed credentials are public classroom fixtures. The hardened database stores Argon2id hashes and encrypted TOTP seeds.

**Try the main workflow.** Sign in as Alice, search Activity for `Salary`, open the receipt and post a support note. Transfer `85.00` to Bob with the memo “Shared travel costs”. Alice’s balance becomes $12,395.50 and Bob’s becomes $8,760.25. Check the unchanged total in the admin profile. Freeze and unfreeze Alice’s account, then review the audit history. Each successful transfer persists.

## Verify the build

Use a third PowerShell terminal. The tests operate on isolated temporary databases, so they leave the classroom ledgers intact. Keep both listeners running for the configuration checker only.

```powershell
Set-Location E:\Sec
.\.venv\Scripts\python.exe -m pytest -W error
.\.venv\Scripts\python.exe scripts\check_headers.py
.\.venv\Scripts\python.exe scripts\build_presentation.py
```

| Evidence | Local review · 22–23 December 2026 |
| --- | --- |
| [Automated verification](docs/TEST_RESULTS.md) | **116 of 116 passed** in the 23 December working tree, including 101 banking cases and 15 offline reporting cases. |
| Burp Suite Professional v2026.11 | [61 before](scans/before/burp_before.html) → [3 after](scans/after/burp_after.html). High findings fell from 6 to 0. The remaining items are a local certificate warning and two confirmed false positives. [Review and scope](docs/PROJECT_DOCUMENTATION.md#section-5--practical-testing-evidence). |
| [Before](scans/before/config_check.md) | HTTP, 0 of 6 required headers, readable role cookie and a Server header |
| [After](scans/after/config_check.md) | TLS 1.3 verified against the local PEM, 6 of 6 headers, Secure / HttpOnly / SameSite=Lax and no Server header |
| [Presentation](docs/ApexTrust_Bank_Security_Presentation.pptx) | 15 widescreen slides with speaker notes, editable tables and embedded local screenshots |

The checker has no configurable target. It reads both loopback sign-in pages and uses one ordinary v1 demo login to observe cookies that appear only after authentication. It never saves a cookie value. The [evidence register](scans/README.md) links to the two redacted Burp exports and separate configuration checks. The deck builder reads these HTML files locally and checks the totals on slide 13. The results apply only to the reviewed scope.

## Architecture and controls

- **Presentation.** Jinja templates, local CSS and original SVG artwork support desktop and mobile browsers. Customer pages cover overview, details, transfers, receipts, search and support. Staff have a separate bank overview, freeze controls and audit viewer.
- **Identity.** [Registration and login](v2-secure/bank/auth.py) enforce customer-only onboarding, a 12–128 character password policy and a five-minute TOTP challenge. Five failed factors for one account or 15 from an IP within 15 minutes trigger a 15-minute block. All loopback users may share that IP limit.
- **Request controls.** [Server policy](v2-secure/bank/security.py) rotates session handles and form tokens, applies a 15-minute idle and eight-hour absolute timeout, verifies CSRF on every POST, checks the live role and adds security headers. The [Hypercorn listener](v2-secure/app.py) accepts HTTPS on loopback and suppresses server identification.
- **Payments.** [Customer and admin routes](v2-secure/bank/portal.py) use parameter binding, join records to their owner and select the payer on the server. A signed reference prevents repeat submission. Integer cents, balance checks, both freeze statuses and [one SQLite write transaction](v2-secure/bank/store.py) protect the ledger.
- **Operational scope.** The [initial review](docs/INITIAL_REVIEW.md) and [release report](docs/PROJECT_DOCUMENTATION.md) explain the controls and remaining risks. The Windows and Linux firewall files are commented reference templates. They were never run.

```text
E:\Sec\
├── v1-baseline\         app.py, seed.py, schema.sql, templates, static
├── v2-secure\           app.py, seed.py, bank\ modules, templates, static
├── certs\               certificate guide and local PEM pair
├── scripts\             setup, launchers, bootstrap, reports, deck and firewall references
├── tests\               test_security_controls.py
├── scans\               reviewed Burp HTML and configuration checks
├── docs\                manager’s report, recording plan, slides and screenshots
├── .venv\  .env         generated locally and excluded from Git
└── README.md  requirements.txt  pytest.ini  .gitignore  .gitattributes
```

## Local maintenance

- Keep `.env` with its matching hardened database in secure local storage. Losing the OTP encryption key makes existing enrolled factors unreadable. Setup stops when the database exists and its keys are missing.
- For a fresh rehearsal, stop both services, archive the two local database files privately outside the tracked source tree and rerun setup. Preserve the original `.env` with any database you plan to restore. Never commit real keys, cookies or backups.
- The local TLS leaf is valid for the IP `127.0.0.1`. Use that address exactly. A self-signed certificate and a visible HSTS header on a loopback IP do not demonstrate public browser trust or HSTS persistence.
- If a test account is temporarily locked, respect the 15-minute wait. The test suite advances its own clock for repeatable expiry checks.

## Submission links

| Item | Team entry |
| --- | --- |
| GitHub repository | [INSERT GITHUB REPOSITORY URL] |
| Google Drive recorded demo | [INSERT GOOGLE DRIVE RECORDED DEMO URL] |
| Burp Suite Professional reports | [Before · v1](scans/before/burp_before.html) · [After · v2](scans/after/burp_after.html) |
| Team members and sign-off | [Complete the report cover and section 8](docs/PROJECT_DOCUMENTATION.md) |
