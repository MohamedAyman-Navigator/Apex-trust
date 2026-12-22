# Hardened configuration check

Observed 2026-12-22 20:58:59 UTC on `GET https://127.0.0.1:8443/login`.

| Measurement | Observed |
| --- | --- |
| HTTP status | 200 |
| Transport | TLSv1.3 |
| Certificate and IP verified against local PEM | Yes |
| Server header exposed | No |
| Requested security headers present | 6 of 6 |

## Response headers

| Header | Value |
| --- | --- |
| Strict-Transport-Security | max-age=31536000 |
| Content-Security-Policy | default-src 'none'; style-src 'self'; img-src 'self'; font-src 'self'; script-src 'none'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; connect-src 'none' |
| X-Content-Type-Options | nosniff |
| X-Frame-Options | DENY |
| Referrer-Policy | no-referrer |
| Permissions-Policy | camera=(), microphone=(), geolocation=(), payment=(), usb=() |
| Cache-Control | no-store |

## Cookie attributes

The HTTPS sign-in form creates the session for CSRF protection.
Cookie values are excluded.

| Name | Secure | HttpOnly | SameSite |
| --- | --- | --- | --- |
| __Host-apextrust | Yes | Yes | Lax |

## Scope

This local observation covers response metadata only. It does not establish browser HSTS enforcement on an IP address, a public chain of trust or end-to-end control coverage.
The team will record any separate manual lab evidence in the project report.
