# ApexTrust Bank | Review evidence

I closed the local scan review on **23 December 2026**. Open the HTML copies locally to use Burp’s contents links. The files contain no executable scripts.

| Build | Burp Suite Professional v2026.11 | Separate login configuration check |
| --- | --- | --- |
| v1 · HTTP 5000 | [Before · 61 issues](before/burp_before.html) | [Before · 0 of 6 headers](before/config_check.md) |
| v2 · HTTPS 8443 | [After · 3 issues](after/burp_after.html) | [After · 6 of 6 headers](after/config_check.md) |

The [management report](../docs/PROJECT_DOCUMENTATION.md#section-5--practical-testing-evidence) records our review of the local certificate and two false positives. We retain the scanner’s severity and confidence ratings, issue paths and individual summaries. The reviewed copies omit private request data, submitted test values, cookie values and raw message bodies. Three non-sensitive headings from [before record 1.2](before/burp_before.html#1.2) document the Admin Bank Overview response. Selected headers and two static v2 source excerpts support the review. The original lab files remain outside Git.

## Original export fingerprints

These SHA-256 digests identify the **original exports** before redaction. The shared HTML copies have different hashes.

| Original | SHA-256 |
| --- | --- |
| `burp_before.html` | `705d8006e2043c1f82d9ce632f6c875af2aeaccab9b3700bce24a7277a3267fa` |
| `burp_after.html` | `a6e5f01f72352c1988b0466395f30b7424292fef8da4cc5bf8039c21abc2ba97` |

I keep raw lab evidence in the ignored `.local/burp-originals/` directory. For future reviews, save new exports privately first. The two HTML paths above are tracked. Replace them only with reviewed copies, verify the counts against the originals and check for credentials, session values, private keys and personal data before committing.

## Separate offline reporting utilities

The submitted comparison uses the Burp reports above. For a separate exercise, the optional PowerShell and Python helpers read existing Traditional JSON exports locally. They do not start a scanner, contact a target or change the recorded Burp totals.

Place the optional `zap_report.json` and `zap_report.html` files in each build’s evidence folder. From `E:\Sec`, run the commands below.

```powershell
.\scripts\run_zap_qa.ps1
.\.venv\Scripts\python.exe .\scripts\summarize_zap_reports.py
```

Each alert group contributes one entry to its severity total. Missing files and an empty alert list have different meanings. These reports stay outside Git.
