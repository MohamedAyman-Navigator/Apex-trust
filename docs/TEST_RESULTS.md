# ApexTrust Bank | Defensive acceptance record

**Company Manager · 22 December 2026 · Local review**

I accepted **73 of 73 executed cases**. There were zero failures, errors or skipped cases. I reviewed the test results separately from the [live HTTP report](../scans/before/config_check.md), [live TLS report](../scans/after/config_check.md) and the team’s pending manual lab work.

## Reproduce the result

After [setup](../README.md), run the following from `E:\Sec`. Neither service needs to be running. The optional XML goes in the ignored temporary directory. It can contain workstation metadata and should be kept local.

```powershell
.\.venv\Scripts\pytest.exe tests/test_security_controls.py -W error --junitxml=.venv-temp/results.xml
```

The recorded Windows run used Python 3.12.8, SQLite 3.45.3 and pytest 9.2.0. Its terminal summary was `73 passed in 8.70s`. Runtime varies with the workstation. The [suite](../tests/test_security_controls.py) uses an isolated seeded database for each case. It advances application time locally without changing the machine clock. The authentication tests exercise real password hashes, encrypted OTP seeds and time-based codes.

| Control group | Cases passed | What I checked |
| --- | ---: | --- |
| Seed integrity, registration and credentials | 14 | Opening balances reconcile, passwords use Argon2id, registration forces customer status, enrollment works, weak passwords and invalid sign-ups are rejected. |
| MFA, account lock and IP rate limit | 10 | A password alone grants no banking access. Challenges expire, accepted codes cannot repeat and the fifth account failure blocks for 900 seconds. IP tracking is independent. |
| Roles and record ownership | 10 | Eight protected pages reject an anonymous caller. Database roles and ownership control account, receipt and staff access. A role change takes effect on the next request. |
| SQL and output handling | 3 | Search treats punctuation literally, queries bind variable values, templates escape output and notes stay private. |
| Payments and account status | 19 | Both balances and entries match, invalid amounts leave no change, frozen accounts cannot move money, duplicate forms are refused and concurrent orders preserve funds. |
| CSRF and request limits | 8 | All seven POST endpoints reject missing or mismatched tokens. Duplicate form keys and oversized bodies are rejected. |
| Sessions and audit confidentiality | 4 | Secure cookie flags, handle revocation, idle and absolute limits, and exclusion of credentials and private text from audit details. |
| TLS settings, headers and empty responses | 5 | Normal responses, errors, redirects, static assets, invalid hosts, HEAD and OPTIONS retain the expected behavior and header policy. |
| **Total** | **73** | **All cases passed with Python warnings treated as errors.** |

## Evidence I would show the panel

1. **Payment race.** Two independent sessions each request an $8,000 transfer against $12,480.50. One order succeeds and the other is declined. Alice finishes at $4,480.50 and the total remains $44,555.75.
2. **Rollback.** The test substitutes an unavailable audit writer after the balance and transaction writes. SQLite reverses all changes. The initial 21 ledger entries remain.
3. **Session boundary.** Reopening an earlier payment form after a new login cannot reuse the previous session’s signed payment reference.
4. **Time boundary.** With one second left in the 15-minute block, a correct password still receives HTTP 429 with a one-second retry delay. The next second permits a new MFA challenge.
5. **Server boundary.** An empty response originally lost its status at the WSGI adapter. The corrected adapter sends the status and headers even when no content is returned. Live HEAD requests for the login page, registration page and an SVG asset returned 200 and zero body bytes. A live OPTIONS request to the login route did the same. Both tests and the live listener confirmed the fix.

I also reviewed the local interface in Edge at widths from 320 to 1,920 pixels. I completed a new customer’s authenticator enrollment, sign-in and logout, sent the sample $85 payment from a disposable Alice account, searched activity, posted a note and exercised both staff status actions. These are functional observations. The automated pass rate is specific to the named cases and independent lab evidence remains pending in [section 5](PROJECT_DOCUMENTATION.md).
