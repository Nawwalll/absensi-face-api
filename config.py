from datetime import date, datetime, timedelta
from typing import Dict, List

SCHOOL_TITLE = "Absensi harian SMA MUAD"
DATE_FORMAT = "%Y-%m-%d"
DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"

COHORT_CLASSES: Dict[str, List[str]] = {
    "Kelas 1": [
        "X Ibnu Thufail",
        "X Biruni",
        "X Al Haytham",
        "X Piri Reis",
        "X An Nafis",
    ],
    "Kelas 2": [
        "XI Umar Khayyam",
        "XI Asmai",
        "XI Idrisi",
        "XI Abbas",
        "XI Az Zahrani",
    ],
    "Kelas 3": [
        "XII Al Batani",
        "XII Ar Razi",
        "XII Al Kindi",
        "XII Al Mas'udi",
        "XII Ibnu Majid",
    ],
}

DEFAULT_STUDENTS = [f"Siswa {i}" for i in range(1, 7)]
UMAR_KHAYYAM_STUDENTS = ["Fahmi", "Nawwal", "Raffi", "Azka", "Attila", "Atan"]


def get_students_by_class(class_name: str) -> List[str]:
    if class_name == "XI Umar Khayyam":
        return UMAR_KHAYYAM_STUDENTS.copy()
    return DEFAULT_STUDENTS.copy()


def get_all_classes() -> List[str]:
    classes: List[str] = []
    for class_list in COHORT_CLASSES.values():
        classes.extend(class_list)
    return classes


def get_weekday_dates(reference_date: date) -> List[date]:
    monday = reference_date - timedelta(days=reference_date.weekday())
    return [monday + timedelta(days=offset) for offset in range(5)]


def format_date(d: date) -> str:
    return d.strftime(DATE_FORMAT)


def parse_date(value: str) -> date:
    return datetime.strptime(value, DATE_FORMAT).date()
