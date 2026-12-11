import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

DB_PATH = Path(__file__).parent / "attendance.db"


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                uid INTEGER,
                name TEXT,
                privilege INTEGER DEFAULT 0,
                role TEXT DEFAULT 'User',
                card TEXT DEFAULT '',
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS attendance_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                uid INTEGER,
                user_id TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                status INTEGER DEFAULT 0,
                status_label TEXT DEFAULT 'Other',
                punch INTEGER DEFAULT 0,
                punch_label TEXT DEFAULT 'Check-In',
                UNIQUE(user_id, timestamp)
            );

            CREATE TABLE IF NOT EXISTS device_info (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                device_name TEXT,
                firmware TEXT,
                serial_number TEXT,
                platform TEXT,
                device_time TEXT,
                users_count INTEGER DEFAULT 0,
                fingers_count INTEGER DEFAULT 0,
                records_count INTEGER DEFAULT 0,
                last_sync TEXT
            );
            """
        )
        defaults = {
            "device_ip": "192.168.1.201",
            "device_port": "4370",
            "comm_key": "0",
            "auto_sync_seconds": "0",
        }
        for k, v in defaults.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v)
            )


def get_settings() -> Dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        data = {r["key"]: r["value"] for r in rows}
        return {
            "device_ip": data.get("device_ip", "192.168.1.201"),
            "device_port": int(data.get("device_port", "4370")),
            "comm_key": int(data.get("comm_key", "0")),
            "auto_sync_seconds": int(data.get("auto_sync_seconds", "0")),
        }


def save_settings(
    device_ip: str, device_port: int, comm_key: int, auto_sync_seconds: int = 0
) -> Dict[str, Any]:
    with get_conn() as conn:
        pairs = [
            ("device_ip", device_ip.strip()),
            ("device_port", str(int(device_port))),
            ("comm_key", str(int(comm_key))),
            ("auto_sync_seconds", str(max(0, int(auto_sync_seconds)))),
        ]
        conn.executemany(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            pairs,
        )
    return get_settings()


def save_device_info(info: Dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO device_info (
                id, device_name, firmware, serial_number, platform,
                device_time, users_count, fingers_count, records_count, last_sync
            ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                device_name = excluded.device_name,
                firmware = excluded.firmware,
                serial_number = excluded.serial_number,
                platform = excluded.platform,
                device_time = excluded.device_time,
                users_count = excluded.users_count,
                fingers_count = excluded.fingers_count,
                records_count = excluded.records_count,
                last_sync = excluded.last_sync
            """,
            (
                info.get("device_name"),
                info.get("firmware"),
                info.get("serial_number"),
                info.get("platform"),
                info.get("device_time"),
                info.get("users_count", 0),
                info.get("fingers_count", 0),
                info.get("records_count", 0),
                info.get("last_sync"),
            ),
        )


def get_device_info() -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM device_info WHERE id = 1").fetchone()
        return dict(row) if row else None


def get_user_by_id(user_id: str) -> Optional[Dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE user_id = ?", (str(user_id),)
        ).fetchone()
        return dict(row) if row else None


def get_next_uid() -> int:
    with get_conn() as conn:
        row = conn.execute("SELECT COALESCE(MAX(uid), 0) AS max_uid FROM users").fetchone()
        return int(row["max_uid"]) + 1


def upsert_users(users: List[Dict[str, Any]]) -> int:
    with get_conn() as conn:
        for u in users:
            conn.execute(
                """
                INSERT INTO users (user_id, uid, name, privilege, role, card, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(user_id) DO UPDATE SET
                    uid = excluded.uid,
                    name = excluded.name,
                    privilege = excluded.privilege,
                    role = excluded.role,
                    card = excluded.card,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    str(u["user_id"]),
                    u.get("uid"),
                    u.get("name") or "",
                    u.get("privilege", 0),
                    u.get("role", "User"),
                    str(u.get("card") or ""),
                ),
            )
    return len(users)


def delete_user_local(user_id: str) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM users WHERE user_id = ?", (str(user_id),))


def upsert_attendance(logs: List[Dict[str, Any]]) -> int:
    inserted = 0
    with get_conn() as conn:
        for log in logs:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO attendance_logs
                (uid, user_id, timestamp, status, status_label, punch, punch_label)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    log.get("uid"),
                    str(log["user_id"]),
                    log["timestamp"],
                    log.get("status", 0),
                    log.get("status_label", "Verify"),
                    log.get("punch", 0),
                    log.get("punch_label", "Check-In"),
                ),
            )
            inserted += cur.rowcount
    return inserted


def list_users(search: str = "") -> List[Dict[str, Any]]:
    with get_conn() as conn:
        if search.strip():
            q = f"%{search.strip()}%"
            rows = conn.execute(
                """
                SELECT u.*, COUNT(a.id) AS total_logs
                FROM users u
                LEFT JOIN attendance_logs a ON a.user_id = u.user_id
                WHERE u.user_id LIKE ? OR u.name LIKE ? OR u.card LIKE ?
                GROUP BY u.user_id
                ORDER BY CAST(u.user_id AS INTEGER), u.user_id
                """,
                (q, q, q),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT u.*, COUNT(a.id) AS total_logs
                FROM users u
                LEFT JOIN attendance_logs a ON a.user_id = u.user_id
                GROUP BY u.user_id
                ORDER BY CAST(u.user_id AS INTEGER), u.user_id
                """
            ).fetchall()
        return [dict(r) for r in rows]


def list_attendance(
    search: str = "",
    date_from: str = "",
    date_to: str = "",
    user_id: str = "",
    limit: int = 500,
) -> List[Dict[str, Any]]:
    clauses = []
    params: List[Any] = []

    if search.strip():
        q = f"%{search.strip()}%"
        clauses.append(
            "(a.user_id LIKE ? OR COALESCE(u.name, '') LIKE ? OR a.punch_label LIKE ?)"
        )
        params.extend([q, q, q])
    if date_from.strip():
        clauses.append("date(a.timestamp) >= date(?)")
        params.append(date_from.strip())
    if date_to.strip():
        clauses.append("date(a.timestamp) <= date(?)")
        params.append(date_to.strip())
    if user_id.strip():
        clauses.append("a.user_id = ?")
        params.append(user_id.strip())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT a.id, a.uid, a.user_id,
               COALESCE(NULLIF(u.name, ''), 'User #' || a.user_id) AS user_name,
               a.timestamp, a.status, a.status_label, a.punch, a.punch_label
        FROM attendance_logs a
        LEFT JOIN users u ON u.user_id = a.user_id
        {where_sql}
        ORDER BY a.timestamp DESC
        LIMIT ?
    """
    params.append(limit)
    with get_conn() as conn:
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


def get_daily_summary(target_date: str) -> Dict[str, Any]:
    with get_conn() as conn:
        users = conn.execute(
            "SELECT user_id, name, role FROM users ORDER BY CAST(user_id AS INTEGER), user_id"
        ).fetchall()
        logs = conn.execute(
            """
            SELECT user_id, MIN(timestamp) AS first_in, MAX(timestamp) AS last_out, COUNT(*) AS punches
            FROM attendance_logs
            WHERE date(timestamp) = date(?)
            GROUP BY user_id
            """,
            (target_date,),
        ).fetchall()

    log_map = {r["user_id"]: dict(r) for r in logs}
    rows = []
    present_count = 0
    for u in users:
        uid_str = u["user_id"]
        entry = log_map.get(uid_str)
        if entry:
            present_count += 1
            first_in = entry["first_in"]
            last_out = entry["last_out"] if entry["punches"] > 1 else "—"
            duration = "—"
            if entry["punches"] > 1:
                try:
                    t1 = datetime.strptime(entry["first_in"], "%Y-%m-%d %H:%M:%S")
                    t2 = datetime.strptime(entry["last_out"], "%Y-%m-%d %H:%M:%S")
                    mins = max(0, int((t2 - t1).total_seconds() // 60))
                    duration = f"{mins // 60}h {mins % 60}m"
                except Exception:
                    duration = "—"
            rows.append(
                {
                    "user_id": uid_str,
                    "name": u["name"] or f"User #{uid_str}",
                    "role": u["role"],
                    "status": "Present",
                    "first_in": first_in[11:] if len(first_in) >= 19 else first_in,
                    "last_out": last_out[11:] if last_out != "—" and len(last_out) >= 19 else last_out,
                    "punches": entry["punches"],
                    "duration": duration,
                }
            )
        else:
            rows.append(
                {
                    "user_id": uid_str,
                    "name": u["name"] or f"User #{uid_str}",
                    "role": u["role"],
                    "status": "Absent",
                    "first_in": "—",
                    "last_out": "—",
                    "punches": 0,
                    "duration": "—",
                }
            )

    return {
        "date": target_date,
        "total_users": len(users),
        "present": present_count,
        "absent": max(0, len(users) - present_count),
        "rows": rows,
    }


def get_overview_stats(today_str: str) -> Dict[str, Any]:
    with get_conn() as conn:
        total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        total_logs = conn.execute("SELECT COUNT(*) FROM attendance_logs").fetchone()[0]
        today_logs = conn.execute(
            "SELECT COUNT(*) FROM attendance_logs WHERE date(timestamp) = date(?)",
            (today_str,),
        ).fetchone()[0]
        today_present = conn.execute(
            "SELECT COUNT(DISTINCT user_id) FROM attendance_logs WHERE date(timestamp) = date(?)",
            (today_str,),
        ).fetchone()[0]
        return {
            "total_users": total_users,
            "total_logs": total_logs,
            "today_logs": today_logs,
            "today_present": today_present,
        }
