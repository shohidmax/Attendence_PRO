import csv
import io
import json
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import database as db
import zk_service

app = FastAPI(title="Attendence PRO — ZKTeco F22 Dashboard")

BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"
BACKUPS_DIR = BASE_DIR / "backups"
STATIC_DIR.mkdir(exist_ok=True)
BACKUPS_DIR.mkdir(exist_ok=True)


class SettingsPayload(BaseModel):
    device_ip: str = Field(..., min_length=7, max_length=64)
    device_port: int = Field(4370, ge=1, le=65535)
    comm_key: int = Field(0, ge=0, le=999999)
    auto_sync_seconds: int = Field(0, ge=0, le=3600)


class UserPayload(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=16)
    name: str = Field(..., min_length=1, max_length=24)
    role: str = Field("User")
    password: str = Field("", max_length=8)
    card: int = Field(0, ge=0)
    uid: Optional[int] = None


class EnrollPayload(BaseModel):
    temp_id: int = Field(0, ge=0, le=9)


class UnlockPayload(BaseModel):
    seconds: int = Field(3, ge=1, le=15)


class VoicePayload(BaseModel):
    index: int = Field(0, ge=0, le=20)


@app.on_event("startup")
def on_startup() -> None:
    db.init_db()


def _create_backup_files() -> dict:
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    info = db.get_device_info() or {}
    users = db.list_users()
    logs = db.list_attendance(limit=100000)

    users_csv = BACKUPS_DIR / f"users_backup_{stamp}.csv"
    with users_csv.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["UID", "User ID", "Name", "Role", "Card", "Total Logs"])
        for u in users:
            w.writerow([u["uid"], u["user_id"], u["name"], u["role"], u["card"], u["total_logs"]])

    att_csv = BACKUPS_DIR / f"attendance_backup_{stamp}.csv"
    with att_csv.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["User ID", "Name", "Timestamp", "Punch", "Verify Method"])
        for r in logs:
            w.writerow([r["user_id"], r["user_name"], r["timestamp"], r["punch_label"], r["status_label"]])

    full_json = BACKUPS_DIR / f"f22_full_backup_{stamp}.json"
    with full_json.open("w", encoding="utf-8") as f:
        json.dump(
            {"device_info": info, "users": users, "attendance_logs": logs},
            f,
            indent=2,
            ensure_ascii=False,
        )

    return {
        "users_csv": users_csv.name,
        "attendance_csv": att_csv.name,
        "full_json": full_json.name,
        "users_count": len(users),
        "logs_count": len(logs),
    }


@app.get("/")
def serve_index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/api/overview")
def api_overview():
    today_str = date.today().isoformat()
    return {
        "stats": db.get_overview_stats(today_str),
        "device_info": db.get_device_info(),
        "settings": db.get_settings(),
        "today": today_str,
    }


@app.get("/api/daily-report")
def api_daily_report(report_date: str = Query("")):
    target = report_date.strip() or date.today().isoformat()
    return db.get_daily_summary(target)


@app.get("/api/settings")
def api_get_settings():
    return db.get_settings()


@app.post("/api/settings")
def api_save_settings(payload: SettingsPayload):
    saved = db.save_settings(
        payload.device_ip,
        payload.device_port,
        payload.comm_key,
        payload.auto_sync_seconds,
    )
    return {"ok": True, "settings": saved}


@app.post("/api/test-connection")
def api_test_connection(payload: Optional[SettingsPayload] = None):
    cfg = payload.model_dump() if payload is not None else db.get_settings()
    try:
        info = zk_service.test_device_connection(
            cfg["device_ip"], cfg["device_port"], cfg["comm_key"]
        )
        db.save_device_info(info)
        return {"ok": True, "device_info": info}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Connection failed: {exc}")


@app.post("/api/sync")
def api_sync():
    cfg = db.get_settings()
    try:
        info, users, logs = zk_service.fetch_all_from_device(
            cfg["device_ip"], cfg["device_port"], cfg["comm_key"]
        )
        db.save_device_info(info)
        synced_users = db.upsert_users(users)
        new_logs = db.upsert_attendance(logs)
        return {
            "ok": True,
            "device_info": info,
            "synced_users": synced_users,
            "fetched_logs": len(logs),
            "new_logs": new_logs,
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Sync failed: {exc}")


@app.post("/api/sync-time")
def api_sync_time():
    cfg = db.get_settings()
    try:
        new_time = zk_service.sync_device_clock(
            cfg["device_ip"], cfg["device_port"], cfg["comm_key"]
        )
        return {"ok": True, "device_time": new_time}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Time sync failed: {exc}")


@app.get("/api/users")
def api_users(search: str = Query("")):
    return {"users": db.list_users(search=search)}


@app.post("/api/users")
def api_save_user(payload: UserPayload):
    cfg = db.get_settings()
    try:
        saved = zk_service.save_user_on_device(
            ip=cfg["device_ip"],
            port=cfg["device_port"],
            comm_key=cfg["comm_key"],
            user_id=payload.user_id,
            name=payload.name,
            role=payload.role,
            password=payload.password,
            card=payload.card,
            uid=payload.uid,
        )
        db.upsert_users([saved])
        return {"ok": True, "user": saved}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to save user on F22: {exc}")


@app.delete("/api/users/{user_id}")
def api_delete_user(user_id: str):
    cfg = db.get_settings()
    existing = db.get_user_by_id(user_id)
    if not existing:
        raise HTTPException(status_code=404, detail="User not found")
    try:
        zk_service.delete_user_on_device(
            cfg["device_ip"],
            cfg["device_port"],
            cfg["comm_key"],
            uid=int(existing["uid"]),
            user_id=str(existing["user_id"]),
        )
        db.delete_user_local(user_id)
        return {"ok": True, "deleted_user_id": user_id}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to delete user: {exc}")


@app.post("/api/users/{user_id}/enroll")
def api_enroll_user(user_id: str, payload: EnrollPayload = EnrollPayload()):
    cfg = db.get_settings()
    existing = db.get_user_by_id(user_id)
    if not existing:
        raise HTTPException(status_code=404, detail="User not found")
    try:
        ok = zk_service.enroll_finger_on_device(
            cfg["device_ip"],
            cfg["device_port"],
            cfg["comm_key"],
            uid=int(existing["uid"]),
            user_id=str(existing["user_id"]),
            temp_id=payload.temp_id,
        )
        return {"ok": ok, "user_id": user_id, "temp_id": payload.temp_id}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Fingerprint enroll failed: {exc}")


@app.post("/api/device/test-voice")
def api_test_voice(payload: VoicePayload = VoicePayload()):
    cfg = db.get_settings()
    try:
        zk_service.test_voice_on_device(
            cfg["device_ip"], cfg["device_port"], cfg["comm_key"], index=payload.index
        )
        return {"ok": True}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Voice test failed: {exc}")


@app.post("/api/device/unlock")
def api_unlock_door(payload: UnlockPayload = UnlockPayload()):
    cfg = db.get_settings()
    try:
        zk_service.unlock_door_on_device(
            cfg["device_ip"], cfg["device_port"], cfg["comm_key"], seconds=payload.seconds
        )
        return {"ok": True, "seconds": payload.seconds}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Unlock failed: {exc}")


@app.post("/api/device/restart")
def api_restart_device():
    cfg = db.get_settings()
    try:
        zk_service.restart_device(cfg["device_ip"], cfg["device_port"], cfg["comm_key"])
        return {"ok": True}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Restart failed: {exc}")


@app.post("/api/device/backup")
def api_backup_now():
    cfg = db.get_settings()
    try:
        info, users, logs = zk_service.fetch_all_from_device(
            cfg["device_ip"], cfg["device_port"], cfg["comm_key"]
        )
        db.save_device_info(info)
        db.upsert_users(users)
        db.upsert_attendance(logs)
    except Exception:
        pass
    result = _create_backup_files()
    return {"ok": True, "backup": result}


@app.post("/api/device/clear-attendance")
def api_clear_attendance():
    cfg = db.get_settings()
    # Always back up local/device records before clearing device memory
    try:
        info, users, logs = zk_service.fetch_all_from_device(
            cfg["device_ip"], cfg["device_port"], cfg["comm_key"]
        )
        db.save_device_info(info)
        db.upsert_users(users)
        db.upsert_attendance(logs)
    except Exception:
        pass
    backup_info = _create_backup_files()
    try:
        zk_service.clear_attendance_on_device(
            cfg["device_ip"], cfg["device_port"], cfg["comm_key"]
        )
        return {"ok": True, "backup": backup_info}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to clear device logs: {exc}")


@app.get("/api/attendance")
def api_attendance(
    search: str = Query(""),
    date_from: str = Query(""),
    date_to: str = Query(""),
    user_id: str = Query(""),
    limit: int = Query(500, ge=1, le=5000),
):
    rows = db.list_attendance(
        search=search,
        date_from=date_from,
        date_to=date_to,
        user_id=user_id,
        limit=limit,
    )
    return {"logs": rows, "count": len(rows)}


@app.get("/api/export/csv")
def api_export_csv(
    search: str = Query(""),
    date_from: str = Query(""),
    date_to: str = Query(""),
    user_id: str = Query(""),
):
    rows = db.list_attendance(
        search=search,
        date_from=date_from,
        date_to=date_to,
        user_id=user_id,
        limit=50000,
    )
    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.writer(output)
    writer.writerow(["User ID", "Name", "Timestamp", "Punch", "Verify Method"])
    for r in rows:
        writer.writerow(
            [
                r["user_id"],
                r["user_name"],
                r["timestamp"],
                r["punch_label"],
                r["status_label"],
            ]
        )
    output.seek(0)
    filename = f"attendance_f22_{date.today().isoformat()}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
