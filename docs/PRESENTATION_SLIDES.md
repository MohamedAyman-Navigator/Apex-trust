# ApexTrust Bank — Online Banking Portal

**Executive deck · 15 slides · Company Manager, Digital Banking**

This is my speaking copy and the source for the [PowerPoint deck](ApexTrust_Bank_Security_Presentation.pptx). The figures reflect our 23 December 2026 review and the configuration checks from 22 December. I use the [demo checklist](DEMO_CHECKLIST.md) for timing.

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

Each permission applies to the named asset and action. Only staff can use the admin panel.

| Asset | Portal action | Visitor | Customer | Administrator |
| --- | --- | --- | --- | --- |
| Accounts | View details and receipts | No | Own only | No |
| Passwords/Sessions | Register, sign in or sign out | Join or sign in | Sign out | Sign out |
| Ledger/Database | Search activity or transfer | No | Own account | No |
| Support Notes | Read or submit a note | No | Own notes | No |
| Admin Panel | View totals or freeze accounts | No | No | Yes |
| Audit Logs | Read the latest 100 events | No | No | Yes |

**Manager’s notes** I mapped the assets to section 3 of our report. Accounts and receipts use A11 and A12. Passwords and sessions use A02 and A03. The ledger uses A04 and A12 through the application, with no direct database access. Notes use A13, the admin panel A05 and audit logs A14. Staff can see balances and freeze or reopen accounts. Only customers can send payments. An MFA challenge grants no banking access.

## 06. Where could trust break down?

*Threat model*

I reviewed how requests, credentials and data cross the bank’s boundaries.

| Risk | Potential business impact |
| --- | --- |
| SQL injection | Request text changes how a database query behaves. |
| Broken access control | IDOR can expose another customer’s receipt when ownership goes unchecked. |
| Weak authentication | Brute force can compromise a password when attempts are unlimited. |
| Unencrypted HTTP | Private banking traffic lacks transport protection. |
| Cross-site scripting | Untrusted text becomes active content in a browser. |
| Cross-site request forgery | An unintended action carries an existing session cookie. |

**Manager’s notes** IDOR means insecure direct object reference. Knowing a receipt number must never grant access. I required ownership checks, an account lock after five failed attempts, a separate IP limit and MFA. Our threat model also covers risks that require functional tests, including concurrent payments and rollback.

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

**Manager’s notes** I held the prototype after code review. Burp later reported five tentative SQL injection findings across the login, support, search and transfer forms and one cleartext password submission. Jinja already escaped standard HTML in v1. I restricted the prototype to a separate local ledger and fictional credentials.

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

Our application enforces five controls. The sixth is the host policy I propose for deployment.

| Boundary | Control or proposed rule |
| --- | --- |
| Form submission | Verify a CSRF token on every POST and check field types and lengths. |
| Database | Bind all variable values to fixed SQLite statements. |
| HTML output | Escape displayed text and restrict scripts and framing with CSP. |
| Session cookie | Apply Secure, HttpOnly and SameSite=Lax to the __Host-apextrust cookie. |
| Transport | Serve HTTPS on 8443 with six security headers and no Server header. |
| Host firewall | Allow only loopback HTTPS on TCP 8443 per scripts/firewall_windows.ps1. |

**Manager’s notes** The Windows host firewall template in scripts/firewall_windows.ps1 proposes a default block on inbound traffic and one portal exception for loopback HTTPS on TCP 8443. I reviewed the template without applying it. The running portal binds to 127.0.0.1. I keep the signing key, OTP encryption key and TLS private key outside Git.

## 12. What the tests established

*Verification*

The full suite covered 101 banking cases and 15 offline reporting cases.

| Test group | Evidence |
| --- | --- |
| Identity and access | MFA, lockout timing, role changes and ownership checks |
| Request handling | CSRF checks, text limits, escaping and cache headers |
| Payments | Exact cents, frozen accounts and duplicate submissions |
| Recovery and concurrency | Rollback restores balances. Only one of two $8,000 orders posts. |
| Offline reporting | Severity totals, file checks and malformed input |

**Manager’s notes** On 23 December 2026 all 116 cases passed, with no failures or skips. I counted 101 banking checks and 15 offline reporting tests in the local working tree. Those 15 cases use synthetic inputs and exercise a separate report reader. The Burp counts on the next slide come directly from our HTML exports.

## 13. Burp findings fell from 61 to 3

*Before and after*

Burp Suite Professional v2026.11 reported 6 High issues before hardening and 0 after.

| Severity | Before | After |
| --- | ---: | ---: |
| High | 6 | 0 |
| Medium | 1 | 1 |
| Low | 1 | 0 |
| Informational | 53 | 2 |
| Total | 61 | 3 |

**Outcome** 0 confirmed application vulnerabilities remain in the reviewed v2 findings.

**Certificate** 1 Medium · Local self-signed TLS certificate for 127.0.0.1

**False positives** 2 false positives · Login placeholder and SVG path coordinates

| Wire check | Before | After |
| --- | --- | --- |
| Transport | HTTP on 5000 | TLS 1.3 on 8443 |
| Headers | 0 of 6, Server present | 6 of 6, Server absent |
| Session | HttpOnly | Secure, HttpOnly, SameSite=Lax |
| Role cookie | Readable | Absent |

**Reports** [scans/before/burp_before.html](../scans/before/burp_before.html) · [scans/after/burp_after.html](../scans/after/burp_after.html)

**Manager’s notes** I compared scans/before/burp_before.html with scans/after/burp_after.html on 23 December 2026. The raw count fell by 58, or 95.1%. The baseline had five tentative SQL injection findings and a cleartext password submission. The logout CSRF finding disappeared. The new Medium is the expected local certificate trust warning. We confirmed two false positives by matching you@example.com to a login placeholder and the numeric sequence to drawing coordinates in /static/peaks.svg. No confirmed application vulnerabilities remain among these findings. The reports do not establish equivalent authenticated coverage. The separate scans/before/config_check.md and scans/after/config_check.md checks document the TLS negotiation and cookie flags. The later HTTPS response also carries Cache-Control: no-store, max-age=0.

## 14. Evidence ready for submission

*Governance and evidence register*

The technical records are complete. I still need the team details and submission links.

| Evidence | Status | Accountable owner |
| --- | --- | --- |
| Source review and automated tests | Complete | Engineering lead |
| HTTP and HTTPS configuration checks | Complete | Platform lead |
| Burp Suite Professional · before and after | Complete | Security reviewer |
| Findings review and report redaction | Complete | Security reviewer |
| Team details, repository and demo recording | Pending | Company Manager |

**Manager’s notes** I retained all 61 baseline and 3 hardened records in the reviewed copies. Section 5 documents the two false positives and the self-signed certificate. Section 8 links to both reports. I will add the team roster, GitHub URL and Google Drive recording link before submission. A separate approval process applies to public banking.

## 15. My release decision

*Management sign-off*

I approve the supervised classroom demonstration.

| Before a public launch | Required action |
| --- | --- |
| Identity | Replace demo credentials and establish verified enrollment and recovery. |
| Operations | Manage keys and trusted certificates. Prove backup restoration and monitoring. |
| Assurance | Verify authenticated workflows independently and obtain formal approval. |

**Manager’s notes** I approve the classroom demonstration. Our two Burp reports and the automated tests support that decision within their scope. I require independent review of staff and customer workflows, managed credentials, a trusted certificate and proven recovery before the bank handles real deposits.
