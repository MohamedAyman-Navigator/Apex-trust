"""Record only the two ApexTrust loopback configurations. No target option or redirects."""

import html
import http.client
import ssl
import sys
from datetime import UTC, datetime
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
EXPECTED = {
    "Strict-Transport-Security": "max-age=31536000",
    "Content-Security-Policy": "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=()",
}


def observe(secure):
    if secure:
        # Trust only the lab certificate and verify its IP subject alternative name.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_verify_locations(cafile=str(ROOT / "certs" / "cert.pem"))
        connection = http.client.HTTPSConnection(HOST, 8443, timeout=5, context=context)
    else:
        connection = http.client.HTTPConnection(HOST, 5000, timeout=5)
    try:
        connection.connect()
        tls = connection.sock.version() if secure else None
        connection.request("GET", "/login")
        response = connection.getresponse()
        page = response.read(65536)
        if response.status != 200 or b"ApexTrust Bank" not in page:
            raise ValueError("The expected ApexTrust sign-in page is unavailable.")
        headers = response.headers
        cookie_source = headers
        if not secure:
            if b"Classroom prototype" not in page:
                raise ValueError("Expected the fictional prototype on port 5000.")
            # v1 sets its first cookies only on sign-in. One known demo login, no retries.
            connection.request(
                "POST",
                "/login",
                body=urlencode({"email": "alice@apextrust.local", "password": "alice-demo"}),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            result = connection.getresponse()
            result.read()
            if result.status != 302 or result.getheader("Location") != "/dashboard":
                raise ValueError("Expected a seeded prototype and its normal sign-in redirect.")
            cookie_source = result.headers
        cookies = SimpleCookie()
        for header in cookie_source.get_all("Set-Cookie", []):
            cookies.load(header)
        flags = {
            name: (bool(item["secure"]), bool(item["httponly"]), item["samesite"] or "Unset")
            for name, item in cookies.items()
            if name in ("session", "role", "__Host-apextrust")
        }
        return tls, headers, flags
    finally:
        connection.close()


def display(value):
    return html.escape(value, quote=False).replace("|", "&#124;").replace("\n", " ")[:600]


def yes(value):
    return "Yes" if value else "No"


def write_report(secure, observation):
    tls, headers, flags = observation
    version = "Hardened" if secure else "Prototype"
    url = "https://127.0.0.1:8443/login" if secure else "http://127.0.0.1:5000/login"
    present = sum(bool(headers.get(name)) for name in EXPECTED)
    lines = [
        f"# {version} configuration check",
        "",
        f"Observed {datetime.now(UTC).strftime('%Y-%m-%d %H:%M:%S UTC')} on `GET {url}`.",
        "",
        "| Measurement | Observed |",
        "| --- | --- |",
        "| HTTP status | 200 |",
        f"| Transport | {tls or 'HTTP without TLS'} |",
        f"| Certificate and IP verified against local PEM | {'Yes' if secure else 'Not applicable'} |",
        f"| Server header exposed | {yes('Server' in headers)} |",
        f"| Requested security headers present | {present} of {len(EXPECTED)} |",
        "",
        "## Response headers",
        "",
        "| Header | Value |",
        "| --- | --- |",
    ]
    for name in [*EXPECTED, "Cache-Control"]:
        value = headers.get(name)
        lines.append(f"| {name} | {display(value) if value else 'Absent'} |")
    lines += [
        "",
        "## Cookie attributes",
        "",
        (
            "The HTTPS sign-in form creates the session for CSRF protection."
            if secure
            else "The prototype first sets cookies on its normal seeded sign-in response (HTTP 302)."
        ),
        "Cookie values are excluded.",
        "",
        "| Name | Secure | HttpOnly | SameSite |",
        "| --- | --- | --- | --- |",
    ]
    for name, (is_secure, http_only, same_site) in sorted(flags.items()):
        lines.append(f"| {name} | {yes(is_secure)} | {yes(http_only)} | {display(same_site)} |")
    if not flags:
        lines.append("| No expected cookies observed | — | — | — |")
    lines += [
        "",
        "## Scope",
        "",
        (
            "This local observation covers response metadata only. It does not establish browser "
            "HSTS enforcement on an IP address, a public chain of trust or end-to-end control coverage."
        ),
        "The team will record any separate manual lab evidence in the project report.",
        "",
    ]
    folder = ROOT / "scans" / ("after" if secure else "before")
    folder.mkdir(exist_ok=True, parents=True)
    output = folder / "config_check.md"
    output.write_text("\n".join(lines), encoding="utf-8")
    print(f"{output.relative_to(ROOT)} | {tls or 'HTTP'} | headers {present}/6 | cookies {len(flags)}")
    if secure:
        return (
            tls in {"TLSv1.2", "TLSv1.3"}
            and "Server" not in headers
            and all(value in headers.get(name, "") for name, value in EXPECTED.items())
            and flags == {"__Host-apextrust": (True, True, "Lax")}
        )
    return {"session", "role"} <= flags.keys()


def main():
    try:
        before, after = observe(False), observe(True)
        results = [write_report(False, before), write_report(True, after)]
    except (OSError, ValueError, http.client.HTTPException) as exc:
        print(
            f"Cannot complete the check: {exc}\nStart both local scripts after setup.", file=sys.stderr
        )
        return 1
    if not all(results):
        print("Review the observed configuration against the project requirements.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
