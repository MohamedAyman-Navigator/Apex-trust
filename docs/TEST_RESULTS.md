# ApexTrust Bank | Defensive acceptance record

**Company Manager · 23 December 2026 · Local verification**

The full local run passed **116 of 116 cases**, with no failures, errors or skips. I counted **101 banking cases** and **15 offline report-processing cases**. The second group uses synthetic fixtures. The [before](../scans/before/burp_before.html) and [after](../scans/after/burp_after.html) Burp counts come from the two supplied exports.

## Reproduce the result

After [setup](../README.md), run the following from `E:\Sec`. Neither service has to be running. Keep the optional test XML local because it can contain workstation metadata.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -W error -ra --tb=short --junitxml=.venv-temp\results.xml
```

This is the result for the **23 December working tree** on Windows with Python 3.12.8, SQLite 3.45.3 and pytest 9.2.0. The test run included `tests/test_security_controls.py` and `tests/test_zap_reports.py`. A checkout without the local test additions will collect fewer cases. The [banking tests](../tests/test_security_controls.py) use temporary ledgers and a controllable application clock with real password hashing and MFA.

| Control group | Passed | Evidence |
| --- | ---: | --- |
| Ledgers, registration and credentials | 15 | Balances reconcile, older records survive the schema upgrade, hashes use Argon2id, and new users receive the customer role. |
| MFA, lockout and IP limits | 11 | Both sign-in modes, expiry, replay controls, account and IP limits, and sign-in error privacy. |
| Roles and ownership | 10 | Eight protected routes reject anonymous access. Live database roles and ownership govern subsequent requests. |
| SQL, text validation and output | 24 | Bound values, escaped templates, private notes, control-character and markup rejection, permitted memos and boundary lengths. |
| Payments and status | 23 | Correct postings, invalid amounts, duplicates, frozen accounts, rollback, concurrent transfers and signed form reuse. |
| CSRF and request limits | 8 | All seven POST endpoints require a valid token. Duplicate fields and oversized requests are rejected. |
| Sessions and audit confidentiality | 4 | Cookie flags, revocation, idle and absolute timeouts, and exclusion of secrets from audit details. |
| HTTPS, cache policy and response handling | 6 | No-store on sensitive pages, response headers, host checks, errors and empty responses. |
| Offline reporting | 15 | File checks, severity totals, malformed data and local origin validation on synthetic reports. |
| **Total** | **116** | **101 banking cases + 15 offline reporting cases.** |

## Evidence I would show the panel

1. **Payment race.** Two independent sessions each request an $8,000 transfer against $12,480.50. One order succeeds and the other is declined. Alice finishes at $4,480.50 and the total remains $44,555.75.
2. **Rollback.** The test substitutes an unavailable audit writer after the balance and transaction writes. SQLite reverses all changes. The initial 21 ledger entries remain.
3. **Session boundary.** Reopening an earlier payment form after a new login cannot reuse the previous session’s signed payment reference.
4. **Time boundary.** With one second left in the 15-minute block, a correct password still receives HTTP 429 with a one-second retry delay. The next second permits a new MFA challenge.
5. **Server boundary.** An empty response originally lost its status at the WSGI adapter. The corrected adapter sends the status and headers even when no content is returned. Live HEAD requests for the login page, registration page and an SVG asset returned 200 and zero body bytes. A live OPTIONS request to the login route did the same. Both tests and the live listener confirmed the fix.

I also reviewed the local interface in Edge at widths from 320 to 1,920 pixels. I completed a new customer’s authenticator enrollment, sign-in and logout, sent the sample $85 payment from a disposable Alice account, searched activity, posted a note and exercised both staff status actions. The [scan review in section 5](PROJECT_DOCUMENTATION.md#section-5--practical-testing-evidence) and the separate [HTTP](../scans/before/config_check.md) and [HTTPS](../scans/after/config_check.md) observations document the evidence outside pytest. The passing count applies only to the executed tests.
