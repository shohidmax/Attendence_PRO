import csv
import json
from datetime import date
from pathlib import Path

import database as db
import zk_service


def run_backup() -> None:
    db.init_db()
    cfg = db.get_settings()

    # Try live sync from F22 first; fall back to local DB if offline
    try:
        info, users, logs = zk_service.fetch_all_from_device(
            cfg["device_ip"], cfg["device_port"], cfg["comm_key"]
        )
        db.save_device_info(info)
        db.upsert_users(users)
        db.upsert_attendance(logs)
        source = "live F22 sync"
    except Exception as exc:
        print(f"Live sync skipped ({exc}); exporting from local database.")
        source = "local SQLite cache"

    out_dir = Path(__file__).parent / "backups"
    out_dir.mkdir(exist_ok=True)
    today = date.today().isoformat()

    info = db.get_device_info() or {}
    users = db.list_users()
    logs = db.list_attendance(limit=100000)

    users_csv = out_dir / f"users_backup_{today}.csv"
    with users_csv.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["UID", "User ID", "Name", "Role", "Card", "Total Logs"])
        for u in users:
            writer.writerow(
                [u["uid"], u["user_id"], u["name"], u["role"], u["card"], u["total_logs"]]
            )

    att_csv = out_dir / f"attendance_backup_{today}.csv"
    with att_csv.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["User ID", "Name", "Timestamp", "Punch", "Verify Method"])
        for r in logs:
            writer.writerow(
                [r["user_id"], r["user_name"], r["timestamp"], r["punch_label"], r["status_label"]]
            )

    full_json = out_dir / f"f22_full_backup_{today}.json"
    with full_json.open("w", encoding="utf-8") as f:
        json.dump(
            {"device_info": info, "users": users, "attendance_logs": logs},
            f,
            indent=2,
            ensure_ascii=False,
        )

    print(f"Backup complete ({source}):")
    print(f"  Users:      {len(users)} -> {users_csv}")
    print(f"  Attendance: {len(logs)} -> {att_csv}")
    print(f"  Full JSON:  {full_json}")


if __name__ == "__main__":
    run_backup()
