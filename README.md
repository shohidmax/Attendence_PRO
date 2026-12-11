# Attendence PRO — ZKTeco F22 Full Web Dashboard & Backup Suite

A modern, local-first **Web Attendance Dashboard**, **User Management Console**, and **Backup Utility** for the **ZKTeco F22** Fingerprint Time Attendance & Access Control Terminal over **LAN / Wi-Fi (TCP/IP Port `4370`)**.

---

## Key Features

- **Live ZKTeco F22 Sync (`pyzk`):** Connects directly to the ZKTeco F22 over TCP/IP (`192.168.1.201:4370`) using the official ZKTeco protocol and caches all users and attendance records in local **SQLite (`attendance.db`)**.
- **Daily Attendance Report:** View Present / Absent status, First Check-In, Last Check-Out, total punches, and working duration for any selected date.
- **Attendance Logs & CSV Export:** Search by User ID, name, or punch type, filter by date range (`From` – `To`), and export Excel-compatible **UTF-8 CSV** reports in one click.
- **Full User & Employee Management:**
  - **Add / Edit / Delete Users** directly on the ZKTeco F22 terminal (User ID, Full Name, Role: User/Admin, Keypad PIN, RFID Card Number).
  - **Remote Fingerprint Enrollment:** Trigger live 3-scan fingerprint enrollment on the F22 directly from the dashboard.
- **Full Device Settings & Live Controls:**
  - Configure Device IP, Port, Comm Key, and **Auto-Sync** interval (`Off`, `30s`, `1 min`, `5 min`).
  - **Sync Device Clock** with your PC's local time.
  - **Test Voice / Beep**, **Unlock Door Relay (3s)**, **Restart F22**, and **One-Click CSV + JSON Backup**.
  - **Safe Clear Device Logs** (automatically creates a full CSV + JSON backup in `backups/` before clearing device memory).

---

## Architecture (Pull Mode)

```text
[ ZKTeco F22 Terminal ]  <-- TCP/IP Port 4370 (LAN) -->  [ FastAPI + pyzk Backend ]  <-- HTTP :8000 -->  [ Web Dashboard UI ]
   (Device Server)                                         (Client to F22 / Web Server)                     (Browser Client)
                                                                     |
                                                             [ SQLite + backups/ ]
```

---

## Hardware Wiring — ZKTeco F22 Ethernet (`RJ451 / 2 / 3 / 6`)

The ZKTeco F22 exposes 4 Ethernet wires for 10/100BASE-TX LAN (`RJ451`, `RJ452`, `RJ453`, `RJ456`). Wire them to a standard **T568B** Ethernet cable as follows:

| ZKTeco F22 Pin | RJ45 Pin | Standard T568B Wire Color | Signal |
| :--- | :---: | :--- | :---: |
| **`RJ451`** | Pin 1 | Orange-White | TX+ |
| **`RJ452`** | Pin 2 | Orange | TX- |
| **`RJ453`** | Pin 3 | Green-White | RX+ |
| **`RJ456`** | Pin 6 | Green | RX- |

> Leave Pins 4, 5, 7, and 8 (Blue, Blue-White, Brown-White, Brown) unconnected and insulated. Power the F22 with a **12V DC (1.5A–3A)** adapter.

---

## Windows Direct LAN Setup

By default, the ZKTeco F22 uses static IP **`192.168.1.201`** (Port `4370`, Comm Key `0`). When connecting the F22 directly to your PC's Ethernet port, assign a static IP in the `192.168.1.x` subnet via Administrator CMD:

```cmd
netsh interface ip set address name="Ethernet" static 192.168.1.100 255.255.255.0
```

Verify connectivity:
```cmd
ping 192.168.1.201
```

---

## Quick Start (Windows PowerShell)

```powershell
# 1. Create virtual environment & install dependencies
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

# 2. Start the Attendance Web Dashboard
.\.venv\Scripts\uvicorn.exe app:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** in your browser and click **Sync F22**.

### Standalone CLI Backup (CSV + JSON)
```powershell
.\.venv\Scripts\python.exe backup.py
```
Exports `users_backup_<date>.csv`, `attendance_backup_<date>.csv`, and `f22_full_backup_<date>.json` into the `backups/` folder.

---

## Project Structure

| File | Description |
| :--- | :--- |
| `app.py` | FastAPI web server, REST API endpoints, and CSV export |
| `zk_service.py` | ZKTeco F22 (`pyzk`) protocol client, user CRUD, enrollment, and device controls |
| `database.py` | SQLite persistence (`attendance.db`) and daily attendance summary queries |
| `backup.py` | Standalone CLI utility for live sync + CSV/JSON backup |
| `static/index.html` | Single-page Attendance Dashboard & Settings UI |
| `static/styles.css` | Modern dark-mode SaaS dashboard styling |
| `static/app.js` | Frontend state, API integration, modals, auto-sync, and live controls |

---

## REST API Endpoints

- `GET /api/overview` — KPIs, device info, and saved settings
- `GET /api/daily-report?report_date=YYYY-MM-DD` — Daily Present/Absent summary & working duration
- `GET /api/attendance` — Filterable attendance logs (`search`, `date_from`, `date_to`, `user_id`)
- `GET /api/export/csv` — Download filtered attendance logs as UTF-8 CSV
- `GET /api/users` | `POST /api/users` | `DELETE /api/users/{user_id}` — User management on F22 + SQLite
- `POST /api/users/{user_id}/enroll` — Remote fingerprint enrollment on F22
- `POST /api/sync` — Pull latest users & attendance logs from F22
- `POST /api/sync-time` — Sync F22 clock to PC local time
- `POST /api/test-connection` — Test live TCP/IP connection to F22
- `POST /api/device/test-voice` | `POST /api/device/unlock` | `POST /api/device/restart` | `POST /api/device/backup` | `POST /api/device/clear-attendance`
