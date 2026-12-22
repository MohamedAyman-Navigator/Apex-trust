# ApexTrust Bank — Online Banking Portal

**Executive deck · 15 slides · Company Manager, Digital Banking**

This is my speaking copy and the source for the [PowerPoint deck](ApexTrust_Bank_Security_Presentation.pptx). The figures reflect our 22 December 2026 classroom review. I use the [demo checklist](DEMO_CHECKLIST.md) for timing.

## 01. ApexTrust Bank

*Release review*

Online Banking Portal

| Review | Scope |
| --- | --- |
| Software Security | Secure Web Development |
| Company Manager | Digital Banking |

**Manager’s notes** I am responsible for the decision to put our fictional bank’s portal in front of customers. I will show which controls we changed, how we checked them and where the evidence stops.

## 02. The customer’s view of the bank

*Organization and service*

I asked the team to support three everyday banking tasks in one checking account.

| Task | Customer experience |
| --- | --- |
| Check funds | See a balance, find a transaction and open its receipt. |
| Move money | Pay another ApexTrust customer and keep a record. |
| Ask for help | Leave a support note and revisit earlier messages. |

![Alice’s account overview](media/dashboard.png)

**Manager’s notes** We manage a fictional retail bank with three seeded customers and one staff administrator. Alice starts with $12,480.50. All money is synthetic and all transfers stay inside the local ledger.

## 03. From browser to ledger

*Architecture*

I kept both versions on one Windows workstation and gave each a separate database.

| Stage | Responsibility |
| --- | --- |
| Browser | Forms, account views and receipts |
| Hypercorn | TLS on 127.0.0.1 port 8443 |
| Flask | Identity, permissions and validation |
| SQLite | Balances, postings and audit records |

**Manager’s notes** The prototype uses the local Flask listener on port 5000. The second build has its own HTTPS listener and a separate SQLite file. Jinja renders HTML on the server. We use local CSS and artwork, so the runtime needs no external services.

## 04. Which assets matter most?

*Asset inventory*

I classified assets by the harm that loss, alteration or disclosure could cause.

| Priority | Assets | Business consequence |
| --- | --- | --- |
| Critical | Identities, passwords, OTPs and sessions | Someone acts as a customer or member of staff. |
| Critical | Accounts, ledger, receipts and database | Deposits or statements become unreliable. |
| Critical | Admin authority, host and private keys | One failure affects the entire service. |
| High | Endpoints, source code and dependencies | A release introduces unsafe behavior. |
| High | Support notes, logs and raw lab files | Private information leaks or evidence disappears. |

**Manager’s notes** I assigned owners for 15 assets in the management report. The public certificate can be shared, while its corresponding private key must remain confidential. Evidence files are sensitive until reviewed and redacted.

## 05. Who may do what?

*Access matrix*

Our policy separates customer ownership from staff responsibility.

| Portal operation | Visitor | Customer | Administrator |
| --- | --- | --- | --- |
| Register or sign in | Yes | Already signed in | Already signed in |
| View accounts and receipts | No | Own only | No |
| Send money | No | Own active account | No |
| Read or submit notes | No | Own only | No |
| View bank totals and freeze accounts | No | No | Yes |
| Read the audit log | No | No | Yes |

**Manager’s notes** A pending MFA challenge grants only the ability to finish sign-in. The staff screen lists account status, role and balance. It does not let staff initiate customer payments or enter customer receipt pages.

## 06. Where could trust break down?

*Threat model*

I reviewed how requests, credentials and data cross the bank’s boundaries.

| Risk | Potential business impact |
| --- | --- |
| SQL injection | Request text changes how a database query behaves. |
| Broken access control | A customer sees someone else’s receipt or gains staff privileges. |
| Weak authentication | Repeated guesses or a disclosed password undermine identity. |
| Unencrypted HTTP | Private banking traffic lacks transport protection. |
| Cross-site scripting | Untrusted text becomes active content in a browser. |
| Cross-site request forgery | An unintended action carries an existing session cookie. |

**Manager’s notes** These are conceptual risks. We separate what we identified in code review from any later laboratory findings. I also asked for concurrency and rollback tests because ordinary simultaneous payments can put funds at risk.

## 07. Why I held the first release

*Pre-hardening review*

The prototype completed ordinary banking tasks but left key decisions to the browser.

| Area | What we found in the first draft |
| --- | --- |
| Identity | Readable passwords and one-step sign-in |
| Authority | Client-supplied role and payer fields |
| Records | Direct account and receipt lookups |
| Requests | SQL built from text and no form tokens |

![Prototype with the HTTP classroom warning](media/prototype.png)

**Manager’s notes** The navigation and working screens helped us test the concept. My release review also considered role decisions, transport and payment behavior. I kept v1 on loopback with separate synthetic credentials. Jinja already escaped standard HTML in v1.

## 08. A password starts a challenge

*Identity controls*

I require both factors before a customer or administrator can enter the portal.

| Decision | Implementation |
| --- | --- |
| Verify the password | Argon2id protects stored passwords. Registration enforces a 12-character minimum and four character classes. |
| Confirm the person | The five-minute challenge requires a six-digit TOTP. Each code lasts 30 seconds and works once. |
| Issue a session | Rotate the handle and CSRF token. Revoke the server record at logout or after 15 minutes of inactivity. |

**Manager’s notes** The fifth failed password or OTP attempt in a 15-minute window locks the account for 15 minutes. A separate limit covers 15 failures from one IP. HTTP 429 carries the remaining wait. Console codes are disabled by default and permitted only for the demonstration.

## 09. The server decides who has access

*Authorization controls*

I require the current database role and ownership of the requested record.

| Check | Rule |
| --- | --- |
| Registration | The public form always creates a customer. |
| Ownership | Match the account or receipt to the signed-in user. Deny a mismatch with HTTP 403. |
| Staff changes | Recheck the live admin role before freezing or reopening an account. Log the decision. |

![Bank overview after the example payment](media/admin.png)

**Manager’s notes** We use the same layout for the customer and staff experience but separate their authority. Staff can see aggregate deposits and status controls. A customer cannot obtain that permission through a role cookie. The audit viewer shows the latest 100 events.

## 10. One payment, two balanced entries

*Payment integrity*

I checked the books after Alice sent Bob $85 for shared travel costs.

| Account | Before | Change | After |
| --- | --- | --- | --- |
| Alice | $12,480.50 | −$85.00 | $12,395.50 |
| Bob | $8,675.25 | +$85.00 | $8,760.25 |
| Charlie | $23,400.00 | $0.00 | $23,400.00 |
| Total | $44,555.75 | $0.00 | $44,555.75 |

![Receipt for the $85 transfer](media/receipt.png)

**Manager’s notes** The server chooses the payer, checks both accounts and validates a positive amount in cents. It commits two balances, two entries and one audit record together. A signed, session-bound reference prevents duplicate submission. Total deposits stayed unchanged.

## 11. Protecting every request

*Application and transport controls*

I expect independent checks at the form, database, browser and network boundaries.

| Boundary | Implemented control |
| --- | --- |
| Form submission | Session-bound CSRF tokens on every POST, length limits and type checks |
| Database | Fixed statements and bound SQLite values for all variable input |
| HTML output | Explicit Jinja escaping, restrictive CSP and local assets |
| Session cookie | Secure, HttpOnly, SameSite=Lax and a server-side expiry record |
| Transport | TLS-only listener on 8443, security headers and no identifying Server field |

**Manager’s notes** I reviewed proposed default-deny firewall templates for Windows and Linux. They were never applied. The local bind controls network exposure in this exercise. We keep the signing key, the OTP encryption key and the TLS private key outside Git.

## 12. What the tests established

*Verification*

We tested isolated ledgers, Flask responses and the HTTPS server adapter.

| Test group | Evidence |
| --- | --- |
| Identity | Hashing, MFA, replay prevention and lockout timing |
| Authorization | Role changes, owner-only records and 403 audit events |
| Payments | Exact cents, duplicate submissions and frozen accounts |
| Recovery | A failed audit write rolls back both entries and balances. |
| Concurrency | Of two $8,000 orders against Alice’s balance, only one commits. |

**Manager’s notes** On 22 December 2026 all 73 cases passed, with no failures or skips. I also checked form tokens, escaping, security headers and session expiry. The pass rate covers these cases only. Independent assurance remains pending.

## 13. What changed on the wire?

*Before and after*

I compared live sign-in responses and cookie attributes on both loopback listeners.

| Observation | Prototype | Hardened portal |
| --- | --- | --- |
| Transport | HTTP on 5000 | Verified TLS 1.3 on 8443 |
| Required headers | 0 of 6 | 6 of 6 |
| Server identity | Header present | Header absent |
| Session cookie | HttpOnly | Secure, HttpOnly, SameSite=Lax |
| Role cookie | Readable by the browser | Absent |

**Manager’s notes** The local checker trusts only the project certificate and verifies the loopback IP. A self-signed certificate does not establish public trust. Browsers cannot register an IP literal as an HSTS host, even though the response carries the header.

## 14. The evidence register stays open

*Governance*

I separate the checks we completed from the independent evidence still due.

| Evidence | Status | Accountable owner |
| --- | --- | --- |
| Source review and unit tests | Complete | Engineering lead |
| Local before and after reports | Complete | Platform lead |
| Burp Suite, ZAP and sqlmap lab records | Pending | Course reviewers |
| Redaction and evidence sign-off | Pending | Security reviewer |
| Team details, links and recording | Pending | Company Manager |

**Manager’s notes** I will show only the team’s own approved lab results. Section 5 of the report has paired spaces for before and after evidence. Until a reviewer supplies those records, the entries remain pending. No external scanner is included.

## 15. My release decision

*Management sign-off*

I approve the supervised classroom demonstration.

| Before a public launch | Required action |
| --- | --- |
| Identity | Replace demo credentials and establish verified enrollment and recovery. |
| Operations | Manage keys and trusted certificates. Prove backup restoration and monitoring. |
| Assurance | Resolve review findings and obtain formal approval. |

**Manager’s notes** We can now demonstrate a customer payment, bank-wide reconciliation and an auditable access decision. I will keep real customer data and deposits out of this environment until the outstanding operational and assurance requirements are met.
