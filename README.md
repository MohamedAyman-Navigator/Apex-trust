# ApexTrust Bank — Online Banking Portal

I manage this fictional bank’s classroom project. This first commit records our pre-review Flask and SQLite prototype. Read the [initial design review](docs/INITIAL_REVIEW.md) for its limits and release criteria.

Use only fictional information. The prototype runs on **http://127.0.0.1:5000** and stores the demonstration passwords as plain text.

```powershell
Set-Location E:\Sec
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe .\v1-baseline\seed.py
.\scripts\run_baseline.ps1
```

Accounts use the domain `@apextrust.local`. The local handles are `admin`, `alice`, `bob` and `charlie`. Each prototype password is the handle followed by `-demo`. Check the dashboard, transfer form, activity search, account detail, receipt, support and admin views. Keep the service on this computer.
