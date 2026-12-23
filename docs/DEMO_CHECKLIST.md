# ApexTrust Bank | Seven-minute recording plan

**Presenter** · Mohamed Ayman, Company Manager & Project Lead

[Watch the practical recording](https://drive.google.com/file/d/1eSue-CHa3Z_hyagyYCbLfaLz2sSqvk2m/view?usp=sharing) · [GitHub repository](https://github.com/MohamedAyman-Navigator/Apex-trust)

**Audience** · University review panel

**Decision to explain** · I approve a local demonstration with fictional data. Real money remains outside our release scope.

## Prepare before recording

- [ ] Check the six names, student IDs and roles on slide 2 against the [official roster](PROJECT_DOCUMENTATION.md#team-roster).
- [ ] Run `.\scripts\setup.ps1` from `E:\Sec`. It preserves existing ledgers. Check the current balances before rehearsing. A clean seed places $12,480.50 in Alice’s account and $8,675.25 in Bob’s.
- [ ] Use one terminal for `.\scripts\run_baseline.ps1` and a separate private terminal for `.\scripts\run_secure.ps1 -DemoOtpConsole`. Keep the second terminal outside the screen capture.
- [ ] Use separate browser profiles for HTTP and HTTPS because cookies share a host across ports. Use a third, private profile for staff. Confirm that the HTTPS address is the exact loopback address and review the self-signed certificate against the generated local PEM. Keep normal browser certificate checks enabled.
- [ ] In a third terminal run `.\.venv\Scripts\python.exe -m pytest -W error` and `.\.venv\Scripts\python.exe scripts\check_headers.py`. Retain the genuine output for the recording.
- [ ] Open the redacted [Burp before report](../scans/before/burp_before.html) and [Burp after report](../scans/after/burp_after.html) side by side. Have the [HTTP](../scans/before/config_check.md) and [HTTPS](../scans/after/config_check.md) wire checks and the [15-slide deck](ApexTrust_Bank_Security_Presentation.pptx) ready.
- [ ] Use only the [fictional test accounts](../README.md). Hide the address bar when it contains a private search term. Pause the recording or mask input during password, OTP and authenticator enrollment steps.
- [ ] Confirm that Alice and Bob are active. Sign staff into the separate profile in advance if the recording time is tight. Do not execute the firewall references.

## Run of show

| Time | Screen and action | What I explain as manager |
| --- | --- | --- |
| 0:00–0:30 | Slides 1–3 and the landing page | “I manage digital banking at ApexTrust. I asked for one customer experience in two builds, with a separate ledger for each.” Introduce the six project roles on slide 2 and point out the two local ports on slide 3. |
| 0:30–1:10 | Slides 4–6 and the access matrix | Identify identities, balances, credentials and receipts. Explain the difference between a customer’s records and the administrator’s bank-wide status view. |
| 1:10–1:55 | Prototype and [first review](INITIAL_REVIEW.md) | Show the prototype banner, ordinary sign-in and dashboard. Show the redacted [Burp record 1.2](../scans/before/burp_before.html#1.2). The prototype returned the Admin Bank Overview on a login check. Explain the corrected access controls without displaying private request data. |
| 1:55–2:45 | Slides 7–9 and HTTPS sign-in | Show the registration policy, return to sign-in and enter the seeded Alice credentials off camera. Show the six-digit challenge without displaying the code. Complete it privately, then show the rotated session policy and account limit in the code. |
| 2:45–3:35 | Alice’s Overview, Account details, Activity and Support | Read the account number and balance. Search for `Salary`, open Monthly Salary and show its receipt. Submit “Please confirm my statement date.” Show the note history. |
| 3:35–4:20 | Transfer, receipt and slide 10 | Send `85.00` to Bob’s `1000207316` with memo “Shared travel costs”. Confirm the signed receipt, return to Overview and reconcile Alice’s new balance. |
| 4:20–5:05 | Staff profile and slide 11 | Show $44,555.75 in total deposits on a clean demo. Freeze Alice’s account, refresh Alice’s transfer page and show the disabled payment. Unfreeze the account. Show the transfer and status events in the audit log. Point out the proposed HTTPS-only rule on port 8443 and explain that the firewall template was never applied. |
| 5:05–6:05 | Test terminal and slides 12–13 | Show the recorded 116 passes, including 101 banking tests and 15 offline reporting tests. Compare HTTP with TLS 1.3, 0 of 6 with 6 of 6 headers and the cookie flags. In the Burp summaries show 61 findings falling to 3 and 6 High falling to 0. |
| 6:05–6:35 | Slide 14 and [section 5](PROJECT_DOCUMENTATION.md#section-5--practical-testing-evidence) | Explain the Medium change from logout CSRF to the local certificate. Show the [login placeholder](../scans/after/burp_after.html#2) and [SVG coordinates](../scans/after/burp_after.html#3). Both are false positives. No confirmed application vulnerabilities remain in the reported findings. |
| 6:35–7:00 | Slide 15 and submission links | “I approve the classroom demonstration. Managed identity, trusted certificates, recovery tests and independent review remain conditions for a public launch.” Sign out of both roles. |

## Reconciliation card

| Clean-seed demo | Before | Change | After |
| --- | ---: | ---: | ---: |
| Alice · 1000204820 | $12,480.50 | −$85.00 | $12,395.50 |
| Bob · 1000207316 | $8,675.25 | +$85.00 | $8,760.25 |
| Charlie · 1000209624 | $23,400.00 | $0.00 | $23,400.00 |
| **All deposits** | **$44,555.75** | **$0.00** | **$44,555.75** |

Each successful transfer persists. If the demonstration follows a rehearsal, read the actual opening balances and apply the same $85 difference. The [example receipt](media/receipt.png) and [bank overview](media/admin.png) come from a separate disposable copy.

## Recovery and closeout

- [ ] If the code changes, use **Refresh code** in classroom mode. A successful code is single-use. Wait for the next 30-second interval when signing back in. A challenge expires after five minutes.
- [ ] If a browser session idles for 15 minutes, sign in again. Use the automated time-control tests to explain lockout without consuming recording time.
- [ ] If either listener is unavailable, use the saved configuration reports and clearly identify their capture date. Present completed work only.
- [ ] Confirm every temporarily frozen account is active, sign out and stop both processes with Ctrl+C. Close the private terminal.
- [ ] Review the recording for secrets and identifying details. Verify the GitHub and Drive links on [slide 14](PRESENTATION_SLIDES.md) and in [section 8](PROJECT_DOCUMENTATION.md#section-8--submission-links). Confirm both redacted Burp reports open locally.
