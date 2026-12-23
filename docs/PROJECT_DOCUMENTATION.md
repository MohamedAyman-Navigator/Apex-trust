# ApexTrust Bank — Online Banking Portal

**Software Security / Secure Web Development · Pre-launch management report**

| Review detail | Record |
| --- | --- |
| Project owner | Mohamed Ayman · Company Manager & Project Lead |
| Sector and service | Finance → Retail banking → Online Banking Portal |
| Setting | Fictional bank · Windows classroom · Synthetic USD accounts |
| Evidence checkpoint | 23 December 2026 · Burp Suite Professional v2026.11 |
| Decision | Approve a supervised local demonstration. Public launch remains on hold. |
| Course | Software Security / Secure Web Development |

## Team roster

| Name | Student ID | Role |
| --- | --- | --- |
| Mohamed Ayman | 412400556 | Company Manager & Project Lead |
| Abdallah Refaat | 412400364 | Backend & Security Engineering Lead |
| Omar Elmalah | 412400417 | Security Testing & Vulnerability Assessment (Burp Suite / sqlmap) |
| Hamed Ghoneim | 412400159 | Platform, TLS & Firewall Lead |
| Hamed Atef | 412400160 | Application Security & Hardening Verification |
| Mohamed Samir | 412400586 | Documentation, Evidence Review & Presentation Lead |

### My decision

I approve the supervised classroom demonstration. Burp Suite Professional reported **61 issues before hardening and 3 after**. High findings fell from **6 to 0**. The remaining results are one expected local certificate trust warning and two confirmed false positives. [Section 5](#section-5--practical-testing-evidence) records the evidence and the limits of that conclusion.

Our [116 automated cases](TEST_RESULTS.md) passed. They include ownership checks, a race between simultaneous transfers and a forced rollback. The HTTPS sign-in response carried all six required security headers.

The public release decision remains separate. The accounts, keys and workstation are teaching resources. Real deposits would require managed identities and keys, operational resilience, incident response, independent review and formal approval.

## Section 1 — Organization & Web Application Overview

### 1.1 Business and customers

I manage digital banking for ApexTrust Bank, a fictional retail bank. We offer a single USD checking account per customer. We simulate transfers within our own ledger. There is no connection to card networks, payment rails, real customers, external database servers or a third-party identity provider.

| Person | Need | What the portal provides |
| --- | --- | --- |
| Visitor | Join the bank or return to an account | Welcome page, registration, sign-in and authenticator enrollment |
| Customer | Review and move personal funds | Overview, account details, searchable activity, receipts, transfers and a private support history |
| Administrator | Monitor deposits and limit account activity | User roles, balances, active and frozen statuses, status changes and the latest 100 audit events |

The administrator has no payment account. A freeze pauses incoming and outgoing transfers. The customer can still sign in, view activity and ask for help. Our support page is a customer’s note history. A staff ticket inbox and replies are outside the classroom workflow.

![Customer overview with a starting balance of $12,480.50 and recent activity](media/dashboard.png)

### 1.2 Deployment and trust boundaries

```text
Customer or staff browser on this workstation
    |
    +-- HTTP  127.0.0.1:5000  -> Flask prototype -> baseline.sqlite3
    |
    +-- HTTPS 127.0.0.1:8443 -> Hypercorn (TLS) -> Flask request policy
                                                  |-- auth.py     identity and MFA
                                                  |-- portal.py   authorization and banking
                                                  |-- Jinja2      escaped HTML + local CSS/SVG
                                                  +-- store.py    transactions and audit
                                                         |
                                                   bank.sqlite3 on local disk
```

Both builds use Python 3, Flask, Jinja2, CSS, local SVG graphics and the standard SQLite driver. We tested on Python 3.12.8. The [pinned dependencies](../requirements.txt) include argon2-cffi, PyOTP, cryptography, python-dotenv, Hypercorn, pytest and python-pptx. The hardened listener uses [Hypercorn’s WSGI support](https://hypercorn.readthedocs.io/en/latest/how_to_guides/wsgi_apps.html). Its [server configuration](../v2-secure/app.py) disables the identifying header. We keep the prototype on the Flask development listener with debug and reload off.

I distinguish four boundaries in code review.

1. **Browser to server.** A form, cookie, path parameter and query string are all client input. TLS protects the channel. The application still validates each decision.
2. **Password to authenticated session.** A correct password creates a five-minute MFA challenge. Only successful verification creates a session that can reach protected banking pages.
3. **Application to ledger.** The signed cookie carries an opaque handle. Our server checks its digest, expiry and current database role. The ledger decides ownership and available funds under a write lock.
4. **Runtime to repository.** Local databases, signing key, encryption key, certificate and private key stay outside Git. Only fictional seed credentials appear in source. We distribute the code and sanitized reports separately from private lab exports.

Both services share an IP address. Browser cookies are scoped by host and path, independent of port. I use separate browser profiles for the comparison. The hardened cookie has its own name and the application ignores the prototype’s role cookie.

### 1.3 Seeded financial position

| Identity | Role | Account | Initial USD | Account ID | Sample receipt IDs |
| --- | --- | --- | ---: | ---: | --- |
| Morgan Ellis | Administrator | Staff access only | — | — | — |
| Alice Carter | Customer | 1000204820 | $12,480.50 | 1 | 1–7 |
| Bob Walker | Customer | 1000207316 | $8,675.25 | 2 | 8–14 |
| Charlie Reed | Customer | 1000209624 | $23,400.00 | 3 | 15–21 |
| **Total deposits** | | | **$44,555.75** | | **21 postings** |

Each account starts with an opening entry plus six dated postings, including Monthly Salary, Rent Payment and Freelance Invoice. Each customer has one example support note. The opening amount reconciles the signed postings to the displayed balance. New customers start at zero. A clean run of the demonstration moves $85 from Alice to Bob. Alice then holds $12,395.50, Bob holds $8,760.25 and total deposits stay at $44,555.75.

### 1.4 Data model

See the [prototype schema](../v1-baseline/schema.sql) and [hardened schema](../v2-secure/bank/schema.sql). In both builds `id` is a row’s primary key except for the session table. Monetary values are integer US cents. Timestamps are Unix seconds displayed in UTC.

| Table | Relationship and key fields | Business rule in the hardened build |
| --- | --- | --- |
| `users` | Unique case-insensitive email, name, role, password hash, encrypted OTP secret, last accepted TOTP step | One identity per email. Only customer and admin roles are valid. |
| `accounts` | Unique `user_id → users.id` and unique ten-digit number, balance, frozen flag | At most one account per user. Balances stay between 0 and 999,999,999,999 cents. |
| `transactions` | Many rows per `account_id → accounts.id`, signed amount, description, counterparty, optional transfer reference | Every posted transfer has a debit and matching credit with the same reference. The pair of account and reference is unique. |
| `support_notes` | Many rows per `user_id → users.id`, body, time | Only the author can read or append their notes. New notes must contain 1–500 characters on one line. Older notes remain readable. |
| `audit_logs` | Nullable user reference, event, detail, IP and time | A missing actor is possible before authentication. Business notes and secrets stay out of event details. |
| `login_attempts` (v2) | User when known, keyed email tag, peer IP, factor, time, cleared flag and lock expiry times | Independent account and IP counters. Successful MFA clears only the account’s failure count. |
| `auth_sessions` (v2) | Digest primary key, `user_id → users.id`, stage, issue time, last activity | An MFA challenge grants no authenticated banking access. Revocation deletes the server record. |

The v1 users table stores a raw password, and its transactions and audit rows carry fewer fields. The v2 schema uses strict tables, foreign keys, uniqueness and range checks. In a transfer our team takes a SQLite write lock before reading the two accounts. Both balances, both postings and the audit event commit together. A failure rolls back the entire operation.

## Section 2 — Asset Inventory & Criticality Classification

I assign **Critical** where failure can move money, confer authority, disclose credentials or corrupt the ledger. **High** covers private data, evidence and functions whose loss materially disrupts banking. **Internal** covers sanitized working papers. Ratings reflect business impact before safeguards.

| ID | Asset and location | Priority | Business consequence | Responsible team |
| --- | --- | --- | --- | --- |
| A01 | User accounts and roles · `users` | Critical | Loss of identity or staff authority | Identity |
| A02 | Passwords and TOTP enrollment material · `users` | Critical | Account takeover | Identity |
| A03 | Session cookies, CSRF tokens and `auth_sessions` | Critical | Requests attributed to the wrong person | Application |
| A04 | SQLite database and recoverable backups | Critical | Lost balances or a system-wide data disclosure | Data |
| A05 | Admin panel and freeze authority | Critical | Wrongful account restrictions or disclosure across customers | Operations |
| A06 | Application endpoints and submitted fields | High | Unintended actions or disrupted service | Application |
| A07 | Windows host, Python process and listener | Critical | Loss of service or control of the runtime | Platform |
| A08 | Git source, templates and pinned packages | High | Unreviewed code reaches the workstation | Engineering |
| A09 | Signing and OTP encryption keys · `.env` | Critical | Compromise of session trust or second factors | Platform |
| A10 | TLS certificate and private key · `certs/` | Critical | Loss of endpoint identity. The public certificate itself can be shared. | Platform |
| A11 | Account numbers, balances and freeze flags · `accounts` | Critical | Funds unavailable, incorrectly credited or overdrawn | Ledger |
| A12 | Transaction records, references and receipts | Critical | Unreliable statements or duplicate payments | Ledger |
| A13 | Support notes and activity descriptions | High | Disclosure of private context or misleading content | Customer care |
| A14 | Audit logs and login attempt records | High | Inability to reconstruct a decision or enforce limits | Security |
| A15 | Lab records, screenshots and report exports | Internal after review, High while raw | Accidental release of keys, identifiers or session data | Evidence reviewer |

## Section 3 — Asset-to-Feature & Role Access Matrix

The matrix describes **v2**. A dash means no permission. The challenge is a temporary authentication state. It grants no staff or customer role. A local operator manages files outside the portal.

| Asset | Exact route or file boundary | Public / challenge | Customer | Administrator |
| --- | --- | --- | --- | --- |
| A06, A08 | `GET /` and `GET /static/<path:filename>` | Public content | Public content | Public content |
| A01, A02 | `GET, POST /register` | Create customer and see own setup key once | Redirect to overview | Redirect to overview |
| A01, A02, A14 | `GET, POST /login` | Submit credentials | Redirect to overview | Redirect to overview |
| A02, A03, A14 | `GET, POST /mfa` | MFA challenge only | Redirect to overview | Redirect to overview |
| A03 | `POST /logout` | — | Revoke own session | Revoke own session |
| A11, A12 | `GET /dashboard` | — | Own account and last five entries | — |
| A11, A12 | `GET /account/<int:account_id>` | — | Own details and ledger | — |
| A11, A12 | `GET /receipt/<int:tx_id>` | — | Own posting only | — |
| A12, A13 | `GET /transactions/search?q=…` | — | Filter own descriptions | — |
| A11, A12, A14 | `GET, POST /transfer` | — | Pay only from own active account | — |
| A13 | `GET, POST /support` | — | Read and append own notes | — |
| A01, A05, A11, A14 | `GET /admin` and `/admin#audit` | — | — | View users, roles, deposits, status and latest 100 audit events |
| A05, A11, A14 | `POST /admin` | — | — | Explicit freeze or unfreeze action |
| A03, A04, A14 | Database files, raw sessions, attempt counters | — | — | No direct access |
| A07, A08 | Host console, source tree and private package files | — | — | No direct access |
| A09, A10 | `.env` and `certs/key.pem` | — | — | No direct access |
| A10 | TLS handshake at `127.0.0.1:8443` | Public certificate | Public certificate | Public certificate |
| A15 | `scans/before/`, `scans/after/` and `docs/` | — | — | No portal access |

An application administrator is a business user. That account does not grant operating-system privileges. Every POST needs a valid session-bound CSRF token. The search and detail pages are read-only. The administrator can view aggregate information and control account status without entering the customer’s receipt or transfer workflow.

## Section 4 — Risk & Threat Model

I reviewed the portal with three possible sources of harm in mind. A visitor may submit information the bank cannot trust. A signed-in customer may request a record outside their authority. A staff member or workstation operator may make a mistake with powerful controls or private files. Concurrent legitimate activity can also harm the ledger. The matrix below records design risks. Section 5 identifies which findings appeared in the two Burp reports.

| Risk | Assets | Trust boundary and potential harm | Priority before review |
| --- | --- | --- | --- |
| R1 · SQL injection | A04, A06, A11, A12, A13 | A query constructed from request text can interpret data as instructions and expose or alter records. | Critical |
| R2 · Broken access control and IDOR | A01, A03, A05, A11, A12, A13 | A record identifier can reach another customer’s account or receipt if the lookup skips ownership. A role supplied by a browser could expose staff actions. | Critical |
| R3 · Weak authentication and brute force | A01, A02, A03, A14 | Readable passwords, unlimited guesses and a missing second factor undermine our confidence in the user’s identity. | Critical |
| R4 · Unencrypted HTTP | A02, A03, A06, A07, A10 | An unprotected channel provides no transport confidentiality or authenticated endpoint. The classroom listener stays on loopback. | High |
| R5 · Cross-site scripting (XSS) | A03, A06, A08, A12, A13 | Unsafe output handling could turn a note, description or search value into active browser content. Jinja’s default HTML escaping already helps the prototype. | High |
| R6 · Cross-site request forgery (CSRF) | A03, A05, A06, A11, A12 | A browser may carry cookies with a state-changing request that the account holder did not intend. | Critical |
| R7 · Payment integrity and concurrency | A04, A11, A12, A14 | Invalid values, a stale balance, duplicate requests or partial updates can change deposits or overdraw an account. | Critical |
| R8 · Key, source or host compromise | A04, A07, A08, A09, A10, A15 | A leaked key, copied database or unreviewed dependency can affect every user. | Critical |
| R9 · Missing or excessive records | A02, A03, A13, A14, A15 | Missing logs hide important decisions. Overly detailed logs or screenshots may disclose private information. | High |

The risks overlap. A secure channel cannot establish ownership of a receipt. An ownership check cannot keep a payment balanced after a write failure. I require separate evidence for identity, authorization, request integrity and bookkeeping.

## Section 5 — Practical Testing Evidence

### 5.1 Completed Burp Suite Professional v2026.11 scans

On **23 December 2026**, I compared the team’s two reports for the local portal. The [before export](../scans/before/burp_before.html) covers `http://127.0.0.1:5000` and was generated at 13:45:24 EET. The [after export](../scans/after/burp_after.html) covers `https://127.0.0.1:8443` and was generated at 13:48:44 EET. Both identify scanner version `v2026.11`. Each row below counts the individual issues in Burp’s severity summary before the team’s review.

| Burp severity | Before · v1 | After · v2 | What changed |
| --- | ---: | ---: | --- |
| High | 6 | 0 | Five SQL injection findings and one cleartext password submission no longer appear. |
| Medium | 1 | 1 | Logout CSRF disappeared. A separate local certificate trust finding appears on v2. |
| Low | 1 | 0 | The unencrypted communications finding disappeared. |
| Informational | 53 | 2 | Review traced both remaining matches to static content. |
| **Total** | **61** | **3** | **58 fewer reported issues, a 95.1% reduction in count.** |

**Review conclusion.** Of the three v2 findings, one concerns the lab certificate and two are confirmed false positives. **0 confirmed application vulnerabilities remain among the reported findings.** I retain all three in the scanner totals. The exports do not establish identical authenticated coverage across the two builds. They cannot rule out defects in untested routes, roles or workflows.

### 5.2 Before findings and confidence

| Burp record | Severity and count | Evidence from the HTTP prototype |
| --- | --- | --- |
| [1.1–1.5 · SQL injection](../scans/before/burp_before.html#1) | High · 5 | Burp flagged `/login` twice (`email` and `password`), `/support` (`body`), `/transactions/search` (`q`) and `/transfer` (`recipient`). All five have **Tentative** confidence. Source review found SQL built from request strings. |
| [2 · Cleartext submission of password](../scans/before/burp_before.html#2) | High · 1 | The `/login` form submitted a password over HTTP. Burp assigned **Certain** confidence. |
| [3.1 · Cross-site request forgery](../scans/before/burp_before.html#3.1) | Medium · 1 | Burp flagged the authenticated `/logout` action with **Tentative** confidence. |
| [4 · Unencrypted communications](../scans/before/burp_before.html#4) | Low · 1 | The listener at port 5000 used HTTP. |
| [8 · Frameable responses](../scans/before/burp_before.html#8) | Informational · 9 | Potential clickjacking on the home, sign-in, dashboard, transfer and search pages, two account pages and two receipts. |
| [7 · Cookie attributes](../scans/before/burp_before.html#7) | Informational · 1 | The prototype issued a `role` cookie without `HttpOnly`. |
| [5 · Stored input](../scans/before/burp_before.html#5) and [6 · reflected input](../scans/before/burp_before.html#6) | Informational · 3 | One stored and two reflected input observations. The observations alone do not demonstrate browser script execution. |
| [3.2–3.3 · Unauthenticated CSRF](../scans/before/burp_before.html#3.2) | Informational · 2 | Separate unauthenticated observations at `/login` and `/support`. |
| [9 · Backup file](../scans/before/burp_before.html#9) | Informational · 36 | Route heuristics on numbered account and receipt paths. The report does not establish that 36 backup files existed. |
| [10 · Email](../scans/before/burp_before.html#10) and [11 · card number](../scans/before/burp_before.html#11) | Informational · 2 | The sign-in placeholder and SVG coordinate matches also appear in the second report. |

**Observed authentication bypass.** In [Burp record 1.2](../scans/before/burp_before.html#1.2), the SQL injection check on the `/login` password parameter bypassed authentication and returned the **Admin Bank Overview** directly. The HTTP 200 response contained the staff headings *Bank overview*, *Users and accounts* and *Audit log*. The comparison response was HTTP 401. I retained only those headings in the shared evidence. The finding’s Tentative scanner rating remains unchanged.

The informational subtotal reconciles to **9 + 1 + 3 + 2 + 36 + 2 = 53**. Severity describes the reported impact. I retain Burp’s confidence ratings so the panel can distinguish a tentative observation from a demonstrated outcome.

### 5.3 After findings and management decisions

| Burp record | Evidence checked | Decision and owner |
| --- | --- | --- |
| [1 · TLS certificate](../scans/after/burp_after.html#1) · Medium | Burp reports an untrusted certificate. Both the subject and issuer identify `127.0.0.1`. The project certificate verifies against its own public key. | **Expected local configuration.** I accept the self-signed certificate for this supervised lab only. The platform lead must deploy a trusted, renewable certificate before public use. |
| [2 · Email addresses disclosed](../scans/after/burp_after.html#2) · Informational | The highlighted `you@example.com` is the literal placeholder in the email field of [the sign-in template](../v2-secure/templates/login.html). | **Confirmed false positive.** This is example text. No customer email was disclosed by this match. |
| [3 · Credit card numbers disclosed](../scans/after/burp_after.html#3) · Informational | The highlighted sequence is part of the `d` drawing coordinates of the `pine` path in [`/static/peaks.svg`](../v2-secure/static/peaks.svg). | **Confirmed false positive.** The digits draw the illustration. They carry no payment-card data. |

Burp’s raw summary lists two Informational issues and zero entries in its False Positive row. The two dispositions above reflect our subsequent review. Reclassifying them in the raw table would obscure what the tool actually reported.

### 5.4 Hardened response evidence

I checked the HTTP/2 responses to [`GET /login`](../scans/after/burp_after.html#2) and [`GET /static/peaks.svg`](../scans/after/burp_after.html#3) in `burp_after.html`. Both carried the six required security headers and the additional response policies below. The login response also set the session cookie.

| Response field | Observed value or status |
| --- | --- |
| `Strict-Transport-Security` | `max-age=31536000` |
| `Content-Security-Policy` | `default-src 'none'; style-src 'self'; img-src 'self'; font-src 'self'; script-src 'none'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; connect-src 'none'` |
| `X-Content-Type-Options` | `nosniff` |
| `X-Frame-Options` | `DENY` |
| `Referrer-Policy` | `no-referrer` |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=(), payment=(), usb=()` |
| `Cache-Control` and `Pragma` | `Cache-Control: no-store, max-age=0` and `Pragma: no-cache` |
| `Cross-Origin-Opener-Policy` (COOP) | `same-origin` |
| `Cross-Origin-Resource-Policy` (CORP) | `same-origin` |
| `Set-Cookie` on `/login` | `__Host-apextrust=[REDACTED]; Secure; HttpOnly; Path=/; SameSite=Lax`. No `Domain` attribute or separate `role` cookie. |
| `Server` | Absent from both responses. |

### 5.5 Evidence register

| Evidence | Status | Scope and record |
| --- | --- | --- |
| Burp Suite Professional · before and after | **Complete** | [61 findings](../scans/before/burp_before.html) and [3 findings](../scans/after/burp_after.html). The shared HTML copies retain paths, severity, confidence, selected headers and the two static excerpts. [Handling record](../scans/README.md). |
| Local configuration checks · 22 December | **Complete** | [HTTP](../scans/before/config_check.md) and [HTTPS](../scans/after/config_check.md). The checker negotiated TLS 1.3 with the local PEM. The newer Burp capture also records `max-age=0`. |
| Automated checks · 23 December | **Complete** | [116 passed, 0 failed, 0 skipped](TEST_RESULTS.md). The local suite included 101 banking checks and 15 tests of offline report handling. |
| Code and workflow review | **Complete** | [Initial review](INITIAL_REVIEW.md), [customer overview](media/dashboard.png), [receipt](media/receipt.png) and [administration](media/admin.png). Tests cover roles, ownership, MFA, payments and audit behavior separately. |

## Section 6 — Before & After Security Comparison

I compare the reported findings, live response checks and application behavior separately. The rows marked **Observed** come from the two configuration checks and the response excerpts in section 5.

| Decision | v1 baseline | v2 hardened |
| --- | --- | --- |
| Burp Suite Professional v2026.11 | [61 total · 6 High, 1 Medium, 1 Low, 53 Informational](../scans/before/burp_before.html) | [3 total · 0 High, 1 Medium, 0 Low, 2 Informational](../scans/after/burp_after.html) |
| Review of residual findings | The cleartext password submission and SQL construction blocked release. | The local certificate is a deployment condition. The two static matches are false positives. No confirmed application vulnerability remains in the reviewed findings. |
| Transport · Observed | HTTP on port 5000 | TLS 1.3 negotiated on port 8443. Local certificate and IP verified against the project PEM. |
| Response metadata · Observed | 0 of 6 required security headers, Server present | 6 of 6 present, Server absent |
| Session cookie · Observed | `session` has HttpOnly by Flask default, Secure off, SameSite unset | `__Host-apextrust` has Secure, HttpOnly, SameSite=Lax and path `/` |
| Browser authority · Observed | Separate readable `role` cookie | No role cookie issued |
| Query construction | Several request strings appear in SQL | Static SQL with `?` parameters for every variable. Literal substring search. |
| Password storage | Readable fictional passwords | Argon2id hashes, 64 MiB memory, three passes and two lanes. Registration requires 12–128 characters with upper, lower, digit and special character. |
| Attempt controls | No counters or second factor | Five failures per account or 15 per IP within 15 minutes trigger a 15-minute block with HTTP 429 and Retry-After. TOTP is required. |
| Sessions | Default signed session and a per-process signing key | Random keys in `.env`, rotated handles after each authentication step, server revocation, 15-minute idle limit and eight-hour maximum |
| Registration and roles | Role supplied by form. Admin handler checks only sign-in. | Public registration always creates a customer. Administrator permissions come from SQLite. |
| Accounts and receipts | Direct record lookup for a signed-in user | Match ID and owner in the same query. Missing or unauthorized records return HTTP 403. |
| Payments | Basic amount parsing and form-supplied payer, limited business checks | Server-selected payer, exact cents, both accounts active, sufficient funds, unique signed reference and atomic posting |
| Form and output controls | No CSRF tokens. Default Jinja HTML escaping. | Every POST validates a session token. Name, memo, note and search fields reject markup and control characters. Templates escape output and CSP restricts scripts. |
| Audit history | Seed, transfer and status events | Authentication events, failed factors, limits, access denials, payments, freezes, expiry and logout |
| Local reports | [Before configuration](../scans/before/config_check.md) · [Burp before](../scans/before/burp_before.html) | [After configuration](../scans/after/config_check.md) · [Burp after](../scans/after/burp_after.html) |

I checked the six baseline headers separately from the additional cache and cross-origin policies. Section 5.4 lists the exact values in the later HTTPS capture.

**Transport limitation.** An IP address cannot become an HSTS host according to [MDN’s HSTS reference](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Strict-Transport-Security). The header is visible in the lab. The actual local channel depends on the TLS-only listener and certificate verification. A self-signed leaf is not publicly trusted. For public deployment I require a controlled DNS name and a trusted, renewable certificate.

## Section 7 — Mitigation Strategies & Implementation Summary

### 7.1 Control ownership and traceability

Paths in this table are relative to [v2-secure](../v2-secure/), except for explicitly linked project scripts.

| Asset | Threat | Mitigation I require | Exact implementation or responsibility |
| --- | --- | --- | --- |
| A01 · User identities | R2, R3 | No self-assigned staff access | `bank/auth.py → register` sets customer. `bank/security.py → current_identity` joins the live user and session. |
| A02 · Credentials | R3, R9 | One-way password storage, encrypted TOTP seeds and no replay | `bank/credentials.py → HASHER, strong_password, make_otp, totp`. `bank/auth.py → mfa` records the last accepted 30-second step. |
| A03 · Sessions and tokens | R2, R3, R5, R6 | Clear authentication state at each transition, revoke on logout and validate CSRF before writes | `bank/security.py → rotate_session, end_session, expired, validate_request` and `bank/__init__.py → create_app` cookie flags |
| A04 · Database | R1, R7, R8 | Bind values, enforce data constraints and roll back failed writes | `bank/store.py → connect, atomic`, `bank/schema.sql` and fixed queries in `bank/auth.py` and `bank/portal.py` |
| A05 · Admin panel | R2, R6 | Restrict access and recheck privilege at the write boundary | `bank/portal.py → admin`, `admin_only` and `bank/security.py → recheck`. Explicit status actions avoid toggling a stale state. |
| A06 · Endpoints | R1, R4, R5, R6 | Verify host and HTTPS, bound request bodies, check field types and use CSRF | `bank/__init__.py → create_app` sets 16 KiB body limit. `bank/security.py → validate_request, harden` and route-level validators handle the rest. |
| A07 · Server | R4, R8 | Restrict listener, suppress identifying server metadata and review firewall rules | `app.py → server_config, asgi_app` and the two reference templates described below |
| A08 · Source | R5, R8 | Review changes, pin dependencies, escape HTML and check SQL construction | [requirements.txt](../requirements.txt), `bank/security.py → install` and `test_bound_sql_by_construction` and `test_escaping_is_enabled_and_rendering_avoids_unsafe_sinks` |
| A09 · Secrets | R3, R8 | Separate random signing and encryption keys, fail closed when absent | [bootstrap.py](../scripts/bootstrap.py) `ensure_secrets`, `bank/__init__.py → create_app` and [.gitignore](../.gitignore) |
| A10 · TLS identity | R4, R8 | Issue a loopback certificate, protect the key and verify the local trust anchor | [bootstrap.py](../scripts/bootstrap.py) `ensure_certificate`, `app.py → server_config` and [check_headers.py](../scripts/check_headers.py) `observe` |
| A11 · Balances | R2, R7 | Select payer from verified identity, check both flags, enforce positive cents and available funds | `bank/portal.py → my_account, parse_cents, transfer` and `bank/store.py → atomic` |
| A12 · Receipts | R2, R7 | Match ownership, pair debit and credit, reject duplicate payment references | `bank/portal.py → account_detail, receipt, payment_reference, transfer` and the transaction uniqueness constraint |
| A13 · Notes and descriptions | R1, R2, R5 | Scope by author, store text as values and escape on display | `bank/validation.py → TEXT_FIELDS` caps memos at 140, notes at 500, names at 80 and searches at 100. `bank/portal.py → support, search, transfer` and the Jinja templates apply these rules. |
| A14 · Security records | R3, R9 | Throttle by identity and peer IP, log decisions with fixed event names and limit visibility | `bank/auth.py → account_tag, limits, failure`, `bank/store.py → audit`, `bank/security.py → http_error`, `bank/portal.py → admin` |
| A15 · Evidence | R8, R9 | Omit cookie values and review all exports before sharing | [check_headers.py](../scripts/check_headers.py) `write_report`, [scan handling](../scans/README.md) and the review register in section 5 |

### 7.2 Decisions that protect money

For an $85 payment I can trace the amount through the system as 8,500 cents. The server validates a payment reference bound to the current login. It enters `BEGIN IMMEDIATE`, rechecks the customer session and reads both account states. It rejects self-payments, negative or zero amounts, fractions of a cent, insufficient funds, frozen endpoints, duplicate references and unexpected payer fields. A signed reference binds the submission to a session. It does not replace a separate customer confirmation of the payment details.

| Stage | Alice | Bob | Charlie | Total deposits |
| --- | ---: | ---: | ---: | ---: |
| Before | $12,480.50 | $8,675.25 | $23,400.00 | $44,555.75 |
| Posted change | −$85.00 | +$85.00 | $0.00 | $0.00 |
| After | $12,395.50 | $8,760.25 | $23,400.00 | $44,555.75 |

I use [the receipt](media/receipt.png) and [the staff overview](media/admin.png) to reconcile this example. In an isolated test, two simultaneous $8,000 orders compete for Alice’s starting balance. Only one can commit. In a separate test the event store fails after the ledger updates. The transaction rolls back and no payment remains.

### 7.3 Identity and operating policy

A user has five minutes after the password check to submit the current six-digit TOTP. The same 30-second step can succeed only once. The console option is off by default and weakens factor separation when enabled. I permit it only with synthetic identities and a private classroom console. The newly registered customer can enroll a time-based authenticator using the private setup key displayed once.

The application reads the peer address directly. It has no trusted forwarding proxy. Everyone on the same loopback address shares the IP limit. We retain the account lock for 900 seconds from the triggering failure. Repeated requests during the lock do not extend it. On successful MFA we clear that identity’s failure count, retain IP rate history, purge failure rows older than a day and clean up old session records. Expired session records cannot authorize requests, even before cleanup.

### 7.4 Firewall and host controls

I authorize a **reference design only**. Both [Windows Defender Firewall](../scripts/firewall_windows.ps1) and [Linux UFW](../scripts/firewall_linux.sh) templates contain commented examples. Neither was executed. Our intended stance is default-deny inbound with only TCP 8443 on loopback eligible for the portal exception. The lab deliberately runs the prototype separately on local port 5000. We propose no inbound network exception for it, database services or a debugger.

Host firewalls can treat loopback specially. An existing allow rule can also change the effective policy. I rely on the explicit `127.0.0.1` binding for the local exercise. Before any separate infrastructure change, the administrator must review active profiles, current rules, management access, change approval and rollback. No firewall enforcement result is claimed.

### 7.5 Remaining approval conditions

- **Identity lead.** Retire all seeded credentials and console OTP. Establish verified enrollment, MFA recovery, approval for high-value transfers and phishing-resistant authentication.
- **Platform lead.** Separate the comparison environment from service infrastructure. Use centrally managed and rotated keys, a trusted DNS certificate, restrictive Windows file permissions, encrypted backups and a tested restore procedure. Local SQLite files remain readable to a sufficiently privileged operating-system user.
- **Operations lead.** Establish independent audit retention, tamper detection and alerts. The classroom audit table shares the same database as the ledger. Determine retention periods and rehearse incident response.
- **Engineering lead.** Review package updates, error handling, availability, concurrent workload capacity and disaster recovery before considering real deposits. SQLite serializes writers.
- **Independent reviewer.** Independently verify authenticated customer and staff workflows and obtain business and compliance sign-off for any public release.

### 7.6 Design references

I used the OWASP guidance on [parameterized queries](https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html), [authorization](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html), [password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html), [authentication controls](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html), [CSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html) and [event logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html) as review criteria. The password composition rule and specific lock thresholds are classroom requirements. The team also consulted [Flask security considerations](https://flask.palletsprojects.com/en/stable/web-security/), [PyOTP’s implementation checklist](https://pyauth.github.io/pyotp/) and the [Hypercorn configuration reference](https://hypercorn.readthedocs.io/en/latest/how_to_guides/configuring.html). These references guide the engineering choices. They do not certify this application for banking use.

## Section 8 — Submission Links

| Deliverable | Link or team entry |
| --- | --- |
| GitHub Repository URL | [https://github.com/MohamedAyman-Navigator/Apex-trust](https://github.com/MohamedAyman-Navigator/Apex-trust) |
| Google Drive Practical Recording URL | [View the practical demonstration](https://drive.google.com/file/d/1eSue-CHa3Z_hyagyYCbLfaLz2sSqvk2m/view?usp=sharing) |
| Before Scan Report · Burp Suite Professional v2026.11 | [`scans/before/burp_before.html`](../scans/before/burp_before.html) · HTTP `127.0.0.1:5000` |
| After Scan Report · Burp Suite Professional v2026.11 | [`scans/after/burp_after.html`](../scans/after/burp_after.html) · HTTPS `127.0.0.1:8443` |
| Locally measured results | [Before](../scans/before/config_check.md) · [After](../scans/after/config_check.md) |
| Executive materials | [Slide text and notes](PRESENTATION_SLIDES.md) · [PowerPoint](ApexTrust_Bank_Security_Presentation.pptx) |
| Recording plan and startup | [Seven-minute walkthrough](DEMO_CHECKLIST.md) · [Project README](../README.md) |

**Report owner** · Mohamed Ayman · Company Manager & Project Lead · 23 December 2026

**Review outcome** · Classroom demonstration approved. External release requires completion of the remaining conditions.
