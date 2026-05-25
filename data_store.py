import json
import os
from datetime import datetime
from pathlib import Path
from threading import RLock
from typing import Dict, List, Tuple

from config import (
    COHORT_CLASSES,
    DATETIME_FORMAT,
    DATE_FORMAT,
    SCHOOL_TITLE,
    format_date,
    get_all_classes,
    get_students_by_class,
)

APP_DIR = Path(__file__).resolve().parent
USER_DATA_DIR = Path(os.path.expanduser("~")) / ".absensi_app"
PROJECT_DB_PATH = APP_DIR / "data.json"

_LOCK = RLock()
_DATA_FILE = PROJECT_DB_PATH


def _get_env_data_file() -> Path | None:
    direct_file = os.getenv("ABSENSI_DATA_FILE", "").strip()
    if direct_file:
        return Path(direct_file).expanduser()

    data_dir = os.getenv("ABSENSI_DATA_DIR", "").strip()
    if data_dir:
        return Path(data_dir).expanduser() / "data.json"

    return None


def _resolve_data_file() -> Path:
    global _DATA_FILE
    env_data_file = _get_env_data_file()
    if env_data_file is not None:
        env_data_file.parent.mkdir(parents=True, exist_ok=True)
        _DATA_FILE = env_data_file
        return _DATA_FILE

    try:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        probe = APP_DIR / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        _DATA_FILE = PROJECT_DB_PATH
        return _DATA_FILE
    except OSError:
        USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
        _DATA_FILE = USER_DATA_DIR / "data.json"
        return _DATA_FILE


def get_data_file_path() -> Path:
    return _resolve_data_file()


def _build_students_map() -> Dict[str, List[str]]:
    students: Dict[str, List[str]] = {}
    for class_name in get_all_classes():
        students[class_name] = get_students_by_class(class_name)
    return students


def _empty_day_attendance(students_map: Dict[str, List[str]]) -> Dict[str, Dict[str, Dict[str, str]]]:
    result: Dict[str, Dict[str, Dict[str, str]]] = {}
    for class_name, student_list in students_map.items():
        result[class_name] = {}
        for student in student_list:
            result[class_name][student] = {
                "status": False,
                "tanggal": "",
            }
    return result


def _default_db() -> Dict:
    today = datetime.now().strftime(DATE_FORMAT)
    now = datetime.now().strftime(DATETIME_FORMAT)
    students_map = _build_students_map()
    return {
        "meta": {
            "school_title": SCHOOL_TITLE,
            "last_reset_date": today,
            "updated_at": now,
        },
        "cohorts": COHORT_CLASSES,
        "students": students_map,
        "attendance_by_date": {
            today: _empty_day_attendance(students_map)
        },
    }


def _is_legacy_schema(raw: Dict) -> bool:
    return bool(raw) and "attendance_by_date" not in raw and "meta" not in raw


def _normalize_db(raw: Dict) -> Tuple[Dict, bool]:
    if not isinstance(raw, dict) or not raw:
        return _default_db(), True

    if _is_legacy_schema(raw):
        return _default_db(), True

    changed = False
    db = raw

    if "meta" not in db or not isinstance(db.get("meta"), dict):
        db["meta"] = _default_db()["meta"]
        changed = True

    if "cohorts" not in db or not isinstance(db.get("cohorts"), dict):
        db["cohorts"] = COHORT_CLASSES
        changed = True

    if "students" not in db or not isinstance(db.get("students"), dict):
        db["students"] = _build_students_map()
        changed = True

    if "attendance_by_date" not in db or not isinstance(db.get("attendance_by_date"), dict):
        db["attendance_by_date"] = {}
        changed = True

    required_students = _build_students_map()
    for class_name, required_list in required_students.items():
        if class_name not in db["students"] or not isinstance(db["students"].get(class_name), list):
            db["students"][class_name] = required_list
            changed = True
        else:
            # Sinkronkan agar nama siswa tetap sesuai struktur saat ini.
            if db["students"][class_name] != required_list:
                db["students"][class_name] = required_list
                changed = True

    today = datetime.now().strftime(DATE_FORMAT)
    attendance_by_date = db["attendance_by_date"]

    # Simpan data 14 hari terakhir agar file tetap ringan.
    keep_keys = sorted(attendance_by_date.keys())[-14:]
    if set(keep_keys) != set(attendance_by_date.keys()):
        db["attendance_by_date"] = {k: attendance_by_date[k] for k in keep_keys}
        attendance_by_date = db["attendance_by_date"]
        changed = True

    if today not in attendance_by_date:
        attendance_by_date[today] = _empty_day_attendance(db["students"])
        db["meta"]["last_reset_date"] = today
        changed = True

    for date_key, day_data in attendance_by_date.items():
        if not isinstance(day_data, dict):
            attendance_by_date[date_key] = _empty_day_attendance(db["students"])
            changed = True
            continue

        for class_name, students in db["students"].items():
            if class_name not in day_data or not isinstance(day_data.get(class_name), dict):
                day_data[class_name] = {}
                changed = True
            for student_name in students:
                entry = day_data[class_name].get(student_name)
                if not isinstance(entry, dict):
                    day_data[class_name][student_name] = {"status": False, "tanggal": ""}
                    changed = True
                else:
                    if "status" not in entry:
                        entry["status"] = False
                        changed = True
                    if "tanggal" not in entry:
                        entry["tanggal"] = ""
                        changed = True

    db["meta"]["updated_at"] = datetime.now().strftime(DATETIME_FORMAT)
    return db, changed


def _save_db_unlocked(db: Dict, data_path: Path) -> None:
    db["meta"]["updated_at"] = datetime.now().strftime(DATETIME_FORMAT)
    data_path.write_text(json.dumps(db, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_db_unlocked(data_path: Path) -> Dict:
    if not data_path.exists():
        db = _default_db()
        _save_db_unlocked(db, data_path)
        return db

    try:
        raw = json.loads(data_path.read_text(encoding="utf-8") or "{}")
    except (json.JSONDecodeError, OSError):
        db = _default_db()
        _save_db_unlocked(db, data_path)
        return db

    db, changed = _normalize_db(raw)
    if changed:
        _save_db_unlocked(db, data_path)
    return db


def load_db() -> Dict:
    data_path = _resolve_data_file()
    with _LOCK:
        return _load_db_unlocked(data_path)


def save_db(db: Dict) -> None:
    data_path = _resolve_data_file()
    with _LOCK:
        _save_db_unlocked(db, data_path)


def get_today_str() -> str:
    return datetime.now().strftime(DATE_FORMAT)


def is_absen_allowed_for_date(date_str: str) -> bool:
    return date_str == get_today_str()


def get_classes_for_cohort(cohort_name: str) -> List[str]:
    db = load_db()
    return list(db.get("cohorts", {}).get(cohort_name, []))


def get_students_for_class(class_name: str) -> List[str]:
    db = load_db()
    return list(db.get("students", {}).get(class_name, []))


def get_class_attendance(date_str: str, class_name: str) -> Dict[str, Dict[str, str]]:
    db = load_db()
    attendance = db.get("attendance_by_date", {})
    if date_str not in attendance:
        # Tanggal lama yang belum ada tetap bisa dilihat sebagai kosong.
        return {
            student: {"status": False, "tanggal": ""}
            for student in db.get("students", {}).get(class_name, [])
        }
    return attendance[date_str].get(class_name, {})


def get_meta() -> Dict[str, str]:
    db = load_db()
    meta = db.get("meta", {})
    return {
        "school_title": str(meta.get("school_title", SCHOOL_TITLE)),
        "last_reset_date": str(meta.get("last_reset_date", get_today_str())),
        "updated_at": str(meta.get("updated_at", datetime.now().strftime(DATETIME_FORMAT))),
    }


def get_day_snapshot(date_str: str) -> Dict[str, Dict[str, Dict[str, str]]]:
    db = load_db()
    attendance = db.get("attendance_by_date", {})
    if date_str in attendance and isinstance(attendance[date_str], dict):
        return attendance[date_str]
    return _empty_day_attendance(db.get("students", {}))


def mark_attendance(class_name: str, student_name: str, date_str: str) -> Tuple[bool, str]:
    if not is_absen_allowed_for_date(date_str):
        return False, "Absensi hanya bisa dilakukan untuk hari ini."
    with _LOCK:
        data_path = _resolve_data_file()
        db = _load_db_unlocked(data_path)
        students = db.get("students", {}).get(class_name, [])
        if student_name not in students:
            return False, "Siswa tidak ditemukan pada kelas ini."

        day_data = db["attendance_by_date"].setdefault(date_str, _empty_day_attendance(db["students"]))
        class_data = day_data.setdefault(class_name, {})
        class_data.setdefault(student_name, {"status": False, "tanggal": ""})

        if bool(class_data[student_name].get("status")):
            return False, "Siswa ini sudah absen hari ini."

        class_data[student_name]["status"] = True
        class_data[student_name]["tanggal"] = datetime.now().strftime(DATETIME_FORMAT)
        _save_db_unlocked(db, data_path)
        return True, "Absensi berhasil disimpan."


def reset_today_attendance() -> None:
    with _LOCK:
        data_path = _resolve_data_file()
        db = _load_db_unlocked(data_path)
        today = get_today_str()
        db["attendance_by_date"][today] = _empty_day_attendance(db["students"])
        db["meta"]["last_reset_date"] = today
        _save_db_unlocked(db, data_path)


def ensure_dataset_dirs(dataset_root: Path) -> None:
    db = load_db()
    dataset_root.mkdir(parents=True, exist_ok=True)
    for class_name, students in db.get("students", {}).items():
        class_dir = dataset_root / class_name
        class_dir.mkdir(parents=True, exist_ok=True)
        for student in students:
            (class_dir / student).mkdir(parents=True, exist_ok=True)
