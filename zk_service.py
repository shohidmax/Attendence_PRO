from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from zk import ZK, const

PUNCH_MAP = {
    0: "Check-In",
    1: "Check-Out",
    2: "Break-Out",
    3: "Break-In",
    4: "OT-In",
    5: "OT-Out",
}

STATUS_MAP = {
    0: "Password",
    1: "Fingerprint",
    2: "Card",
    3: "Password",
    4: "Card / FP",
    15: "Face",
}


def _connect(ip: str, port: int, comm_key: int, timeout: int = 8):
    zk = ZK(
        ip,
        port=port,
        timeout=timeout,
        password=comm_key,
        force_udp=False,
        ommit_ping=True,
    )
    return zk.connect()


def test_device_connection(ip: str, port: int, comm_key: int) -> Dict[str, Any]:
    conn = _connect(ip, port, comm_key)
    try:
        conn.read_sizes()
        dev_time = conn.get_time()
        return {
            "device_name": conn.get_device_name() or "ZKTeco F22",
            "firmware": conn.get_firmware_version() or "",
            "serial_number": conn.get_serialnumber() or "",
            "platform": conn.get_platform() or "",
            "device_time": dev_time.strftime("%Y-%m-%d %H:%M:%S") if dev_time else "",
            "users_count": int(getattr(conn, "users", 0) or 0),
            "fingers_count": int(getattr(conn, "fingers", 0) or 0),
            "records_count": int(getattr(conn, "records", 0) or 0),
            "last_sync": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    finally:
        try:
            conn.disconnect()
        except Exception:
            pass


def fetch_all_from_device(
    ip: str, port: int, comm_key: int
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    conn = _connect(ip, port, comm_key)
    try:
        conn.read_sizes()
        dev_time = conn.get_time()
        info = {
            "device_name": conn.get_device_name() or "ZKTeco F22",
            "firmware": conn.get_firmware_version() or "",
            "serial_number": conn.get_serialnumber() or "",
            "platform": conn.get_platform() or "",
            "device_time": dev_time.strftime("%Y-%m-%d %H:%M:%S") if dev_time else "",
            "users_count": int(getattr(conn, "users", 0) or 0),
            "fingers_count": int(getattr(conn, "fingers", 0) or 0),
            "records_count": int(getattr(conn, "records", 0) or 0),
            "last_sync": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }

        raw_users = conn.get_users() or []
        users = []
        for u in raw_users:
            priv = int(getattr(u, "privilege", 0) or 0)
            role = "Admin" if priv == const.USER_ADMIN else "User"
            users.append(
                {
                    "uid": int(u.uid),
                    "user_id": str(u.user_id),
                    "name": (u.name or "").strip(),
                    "privilege": priv,
                    "role": role,
                    "card": str(getattr(u, "card", "") or ""),
                }
            )

        raw_att = conn.get_attendance() or []
        logs = []
        for a in raw_att:
            ts = a.timestamp
            ts_str = (
                ts.strftime("%Y-%m-%d %H:%M:%S")
                if hasattr(ts, "strftime")
                else str(ts)
            )
            punch = int(getattr(a, "punch", 0) or 0)
            status = int(getattr(a, "status", 0) or 0)
            logs.append(
                {
                    "uid": int(getattr(a, "uid", 0) or 0),
                    "user_id": str(a.user_id),
                    "timestamp": ts_str,
                    "status": status,
                    "status_label": STATUS_MAP.get(status, f"Type {status}"),
                    "punch": punch,
                    "punch_label": PUNCH_MAP.get(punch, f"Punch {punch}"),
                }
            )

        return info, users, logs
    finally:
        try:
            conn.disconnect()
        except Exception:
            pass


def save_user_on_device(
    ip: str,
    port: int,
    comm_key: int,
    user_id: str,
    name: str,
    role: str = "User",
    password: str = "",
    card: int = 0,
    uid: Optional[int] = None,
) -> Dict[str, Any]:
    conn = _connect(ip, port, comm_key)
    try:
        existing_users = conn.get_users() or []
        target_uid = uid
        if target_uid is None:
            for u in existing_users:
                if str(u.user_id) == str(user_id):
                    target_uid = int(u.uid)
                    break
        if target_uid is None:
            max_uid = max((int(u.uid) for u in existing_users), default=0)
            target_uid = max_uid + 1

        privilege = const.USER_ADMIN if role.lower() == "admin" else const.USER_DEFAULT
        conn.set_user(
            uid=int(target_uid),
            name=name.strip()[:24],
            privilege=privilege,
            password=(password or "").strip()[:8],
            group_id="",
            user_id=str(user_id).strip(),
            card=int(card or 0),
        )
        return {
            "uid": int(target_uid),
            "user_id": str(user_id).strip(),
            "name": name.strip()[:24],
            "privilege": privilege,
            "role": "Admin" if privilege == const.USER_ADMIN else "User",
            "card": str(int(card or 0)),
        }
    finally:
        try:
            conn.disconnect()
        except Exception:
            pass


def delete_user_on_device(
    ip: str, port: int, comm_key: int, uid: int, user_id: str
) -> None:
    conn = _connect(ip, port, comm_key)
    try:
        conn.delete_user(uid=int(uid), user_id=str(user_id))
    finally:
        try:
            conn.disconnect()
        except Exception:
            pass


def enroll_finger_on_device(
    ip: str, port: int, comm_key: int, uid: int, user_id: str, temp_id: int = 0
) -> bool:
    conn = _connect(ip, port, comm_key, timeout=60)
    try:
        return bool(conn.enroll_user(uid=int(uid), temp_id=int(temp_id), user_id=str(user_id)))
    finally:
        try:
            conn.disconnect()
        except Exception:
            pass


def sync_device_clock(ip: str, port: int, comm_key: int) -> str:
    conn = _connect(ip, port, comm_key)
    try:
        now = datetime.now()
        conn.set_time(now)
        return now.strftime("%Y-%m-%d %H:%M:%S")
    finally:
        try:
            conn.disconnect()
        except Exception:
            pass


def test_voice_on_device(ip: str, port: int, comm_key: int, index: int = 0) -> None:
    conn = _connect(ip, port, comm_key)
    try:
        conn.test_voice(index=int(index))
    finally:
        try:
            conn.disconnect()
        except Exception:
            pass


def unlock_door_on_device(ip: str, port: int, comm_key: int, seconds: int = 3) -> None:
    conn = _connect(ip, port, comm_key)
    try:
        conn.unlock(time=max(1, min(15, int(seconds))))
    finally:
        try:
            conn.disconnect()
        except Exception:
            pass


def restart_device(ip: str, port: int, comm_key: int) -> None:
    conn = _connect(ip, port, comm_key)
    try:
        conn.restart()
    finally:
        try:
            conn.disconnect()
        except Exception:
            pass


def clear_attendance_on_device(ip: str, port: int, comm_key: int) -> None:
    conn = _connect(ip, port, comm_key)
    try:
        conn.clear_attendance()
    finally:
        try:
            conn.disconnect()
        except Exception:
            pass
