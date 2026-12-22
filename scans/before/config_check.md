# Prototype configuration check

Observed 2026-12-22 20:58:59 UTC on `GET http://127.0.0.1:5000/login`.

| Measurement | Observed |
| --- | --- |
| HTTP status | 200 |
| Transport | HTTP without TLS |
| Certificate and IP verified against local PEM | Not applicable |
| Server header exposed | Yes |
| Requested security headers present | 0 of 6 |

## Response headers

| Header | Value |
| --- | --- |
| Strict-Transport-Security | Absent |
| Content-Security-Policy | Absent |
| X-Content-Type-Options | Absent |
| X-Frame-Options | Absent |
| Referrer-Policy | Absent |
| Permissions-Policy | Absent |
| Cache-Control | Absent |

## Cookie attributes

The prototype first sets cookies on its normal seeded sign-in response (HTTP 302).
Cookie values are excluded.

| Name | Secure | HttpOnly | SameSite |
| --- | --- | --- | --- |
| role | No | No | Unset |
| session | No | Yes | Unset |

## Scope

This local observation covers response metadata only. It does not establish browser HSTS enforcement on an IP address, a public chain of trust or end-to-end control coverage.
The team will record any separate manual lab evidence in the project report.
