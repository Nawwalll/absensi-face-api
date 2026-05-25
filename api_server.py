"""
Jalankan API untuk App Inventor:
1) pip install -r requirements.txt
2) uvicorn api_server:app --host 0.0.0.0 --port 8000 --reload
"""

import base64
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from config import COHORT_CLASSES, DATE_FORMAT, format_date, get_all_classes, get_weekday_dates
from data_store import (
    get_class_attendance,
    get_day_snapshot,
    get_classes_for_cohort,
    get_meta,
    get_students_for_class,
    get_today_str,
    is_absen_allowed_for_date,
    load_db,
    mark_attendance,
    reset_today_attendance,
)
from face_scan import ensure_dataset_structure, get_camera_ui_config, verify_face_bytes


class VerifyRequest(BaseModel):
    expected_class: str
    expected_student: str
    image_base64: str
    date: str | None = None


app = FastAPI(title="Absensi SMA MUAD API", version="1.0.0")
DAY_LABELS = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
APP_DIR = Path(__file__).resolve().parent
MOBILE_HTML_PATH = APP_DIR / "mobile_app.html"

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup_event():
    load_db()
    ensure_dataset_structure()


@app.get("/health")
def health():
    meta = get_meta()
    return {"ok": True, "today": get_today_str(), "updated_at": meta["updated_at"]}


@app.get("/")
def root_home():
    # Kompatibilitas App Inventor: jika yang dipanggil hanya baseUrl,
    # kembalikan payload home agar UI tidak kosong.
    return get_home_data()


@app.get("/mobile", response_class=HTMLResponse)
def mobile_app():
    if not MOBILE_HTML_PATH.exists():
        raise HTTPException(status_code=404, detail="mobile_app.html tidak ditemukan")
    return HTMLResponse(MOBILE_HTML_PATH.read_text(encoding="utf-8"))


def _decode_image_base64(raw_value: str) -> bytes:
    value = raw_value.strip()
    if value.lower().startswith("data:image") and "," in value:
        value = value.split(",", 1)[1]
    value = value.replace("\n", "").replace("\r", "")

    missing_padding = len(value) % 4
    if missing_padding:
        value += "=" * (4 - missing_padding)

    try:
        return base64.b64decode(value, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"image_base64 tidak valid: {exc}") from exc


def _build_verify_response(
    *,
    ok: bool,
    camera_message: str,
    expected_class: str,
    expected_student: str,
    target_date: str,
) -> Dict:
    meta = get_meta()
    if ok:
        saved, save_message = mark_attendance(expected_class, expected_student, target_date)
        if not saved:
            meta = get_meta()
            return {
                "ok": False,
                "verified": True,
                "message": save_message,
                "date": target_date,
                "updated_at": meta["updated_at"],
            }

        meta = get_meta()
        return {
            "ok": True,
            "verified": True,
            "message": "Wajah teridentifikasi",
            "date": target_date,
            "class": expected_class,
            "student": expected_student,
            "updated_at": meta["updated_at"],
        }

    return {
        "ok": False,
        "verified": False,
        "message": "Pastikan kamu absen sesuai dengan nama kamu dan pastikan kamu sedang tidak menggunakan aksesori wajah.",
        "camera_message": camera_message,
        "date": target_date,
        "updated_at": meta["updated_at"],
    }


def _date_label(date_str: str) -> str:
    try:
        parsed = datetime.strptime(date_str, DATE_FORMAT)
    except ValueError:
        return ""
    return DAY_LABELS[parsed.weekday()]


def _resolve_target_date(date_value: str | None) -> str:
    if not date_value:
        return get_today_str()
    try:
        datetime.strptime(date_value, DATE_FORMAT)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Format tanggal harus {DATE_FORMAT}.") from exc
    return date_value


def _build_students_payload(class_name: str, target_date: str) -> Dict:
    students = get_students_for_class(class_name)
    if not students:
        raise HTTPException(status_code=404, detail="Kelas tidak ditemukan")

    attendance = get_class_attendance(target_date, class_name)
    rows: List[Dict] = []
    for name in students:
        row = attendance.get(name, {"status": False, "tanggal": ""})
        rows.append({"name": name, "status": bool(row.get("status")), "tanggal": row.get("tanggal", "")})

    meta = get_meta()
    return {
        "class": class_name,
        "date": target_date,
        "date_label": _date_label(target_date),
        "today": get_today_str(),
        "can_absen": is_absen_allowed_for_date(target_date),
        "students": rows,
        "updated_at": meta["updated_at"],
        "last_reset_date": meta["last_reset_date"],
    }


@app.get("/camera-ui-config")
def camera_ui_config():
    return get_camera_ui_config()


@app.get("/webcam-ui-config")
def webcam_ui_config():
    # Alias kompatibilitas untuk client lama yang masih pakai nama endpoint webcam.
    return get_camera_ui_config()


@app.get("/camera-config")
def camera_config():
    # Alias tambahan agar App Inventor lama tetap bisa menemukan konfigurasi scanner.
    return get_camera_ui_config()


@app.get("/home")
def get_home_data():
    today = get_today_str()
    week_days = [
        {
            "label": DAY_LABELS[d.weekday()],
            "date": format_date(d),
            "is_today": format_date(d) == today,
        }
        for d in get_weekday_dates(datetime.now().date())
    ]
    meta = get_meta()
    return {
        "title": "Absensi harian SMA MUAD",
        "today": today,
        "week_dates": week_days,
        "cohorts": list(COHORT_CLASSES.keys()),
        "camera_ui_config": get_camera_ui_config(),
        "updated_at": meta["updated_at"],
        "last_reset_date": meta["last_reset_date"],
    }


@app.get("/classes/{cohort_name}")
def get_classes(cohort_name: str):
    classes = get_classes_for_cohort(cohort_name)
    if not classes:
        raise HTTPException(status_code=404, detail="Cohort tidak ditemukan")
    return {"cohort": cohort_name, "classes": classes}


@app.get("/classes")
def get_classes_query(cohort_name: str = Query(...)):
    classes = get_classes_for_cohort(cohort_name)
    if not classes:
        raise HTTPException(status_code=404, detail="Cohort tidak ditemukan")
    return {"cohort": cohort_name, "classes": classes}


@app.get("/students/{class_name}")
def get_students(class_name: str, date: str | None = None):
    target_date = _resolve_target_date(date)
    return _build_students_payload(class_name, target_date)


@app.get("/students")
def get_students_query(class_name: str = Query(...), date: str | None = None):
    target_date = _resolve_target_date(date)
    return _build_students_payload(class_name, target_date)


@app.get("/attendance/sync/{class_name}")
def sync_attendance(
    class_name: str,
    date: str | None = None,
    since: str | None = Query(default=None, description="Isi dengan updated_at terakhir dari client"),
):
    payload = _build_students_payload(class_name, _resolve_target_date(date))
    payload["has_changes"] = payload["updated_at"] != since
    return payload


@app.get("/attendance/sync")
def sync_attendance_query(
    class_name: str = Query(...),
    date: str | None = None,
    since: str | None = Query(default=None, description="Isi dengan updated_at terakhir dari client"),
):
    payload = _build_students_payload(class_name, _resolve_target_date(date))
    payload["has_changes"] = payload["updated_at"] != since
    return payload


@app.get("/attendance/full-state")
def full_state(date: str | None = None):
    target_date = _resolve_target_date(date)
    snapshot = get_day_snapshot(target_date)
    meta = get_meta()

    classes_payload: Dict[str, List[Dict]] = {}
    for class_name in get_all_classes():
        students = get_students_for_class(class_name)
        class_rows: List[Dict] = []
        class_data = snapshot.get(class_name, {})
        for student in students:
            row = class_data.get(student, {"status": False, "tanggal": ""})
            class_rows.append(
                {
                    "name": student,
                    "status": bool(row.get("status")),
                    "tanggal": row.get("tanggal", ""),
                }
            )
        classes_payload[class_name] = class_rows

    return {
        "date": target_date,
        "date_label": _date_label(target_date),
        "today": get_today_str(),
        "can_absen": is_absen_allowed_for_date(target_date),
        "updated_at": meta["updated_at"],
        "last_reset_date": meta["last_reset_date"],
        "classes": classes_payload,
    }


@app.post("/attendance/verify-base64")
def verify_base64(payload: VerifyRequest):
    target_date = _resolve_target_date(payload.date)
    image_bytes = _decode_image_base64(payload.image_base64)

    ok, message = verify_face_bytes(
        image_bytes=image_bytes,
        expected_class=payload.expected_class,
        expected_student=payload.expected_student,
    )
    return _build_verify_response(
        ok=ok,
        camera_message=message,
        expected_class=payload.expected_class,
        expected_student=payload.expected_student,
        target_date=target_date,
    )


@app.post("/attendance/verify-file")
async def verify_file(
    request: Request,
    expected_class: str = Query(...),
    expected_student: str = Query(...),
    date: str | None = Query(default=None),
):
    target_date = _resolve_target_date(date)
    image_bytes = await request.body()
    if not image_bytes:
        raise HTTPException(status_code=400, detail="File gambar kosong atau tidak terbaca.")

    ok, message = verify_face_bytes(
        image_bytes=image_bytes,
        expected_class=expected_class,
        expected_student=expected_student,
    )
    return _build_verify_response(
        ok=ok,
        camera_message=message,
        expected_class=expected_class,
        expected_student=expected_student,
        target_date=target_date,
    )


@app.post("/attendance/reset-today")
def reset_today():
    reset_today_attendance()
    meta = get_meta()
    return {
        "ok": True,
        "message": "Absensi hari ini direset.",
        "today": get_today_str(),
        "updated_at": meta["updated_at"],
    }
