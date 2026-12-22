# First design review | ApexTrust Bank

**Owner** · Company Manager, Digital Banking
**Decision** · Permit a classroom demonstration with synthetic data. Keep the first draft off any shared network.

I asked our team to model a small retail bank. Our customers need to see their own balance, search activity, move money and send support notes. Operations staff need to manage account status and review events. The prototype implements those workflows. Its trust decisions are still incomplete.

| Area I reviewed | First-draft implementation | Acceptance criterion for the next release |
| --- | --- | --- |
| Customer identity | The users table stores a readable password. Login creates a session immediately. | Verify an adaptive hash, throttle failures and require a second factor. |
| Account visibility | Account and receipt views look up an ID directly. | Match each record with the authenticated customer, including receipt joins. |
| Staff authority | A cookie changes navigation. The admin view only requires a login. | Look up roles for every request and make public registration customer-only. |
| Data access | Several handlers construct SQL from request text. | Keep all SQL statements fixed and bind every variable. |
| Payments | The submitted form identifies the payer and the server parses an amount. | Choose the source on the server. Check funds, precision and both account states before posting. |
| Browser and transport | HTTP and default session behavior. Jinja escapes HTML by default. | Require HTTPS, hardened cookies, explicit escaping, security headers and form tokens. |
| Accountability | Limited operational history. | Add attributable, secret-free records for security decisions and payments. |

I expect a separate database, independent login secrets and the same visual workflow for the comparison. We will inspect source, exercise ordinary user flows, run automated defensive tests and reserve manual lab evidence for the course team. No external assessment has been recorded at this stage.
