# Attendence PRO — ZKTeco F22 Web Dashboard

A local web dashboard and backup utility for the **ZKTeco F22** fingerprint time attendance & access control terminal over LAN/Wi-Fi (TCP/IP port `4370`).

## Features
- **Live Sync** with ZKTeco F22 (`pyzk`) into local SQLite storage (`attendance.db`)
- **Daily Report** with Present/Absent status, First In, Last Out, punch count, and duration
- **Attendance Logs** with search, date-range filtering, and Excel-compatible CSV export
- **User Management** — Add, Edit, Delete users directly on the F22 + Remote Fingerprint Enrollment
- **Device Controls** — Sync clock, Test Voice/Beep, Unlock Door relay, Restart, Auto-Sync, and One-Click CSV+JSON Backup

## Quick Start (Windows)
```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\uvicorn.exe app:app --host 127.0.0.1 --port 8000
```
Open **http://127.0.0.1:8000** in your browser.
