from __future__ import annotations

import hashlib
import os
import shutil
import time
from pathlib import Path
from typing import Dict, Optional, Tuple

import cv2
import numpy as np

from data_store import ensure_dataset_dirs

BASE_DIR = Path(__file__).resolve().parent


def _resolve_dataset_dir() -> Path:
    dataset_dir = os.getenv("ABSENSI_DATASET_DIR", "").strip()
    if dataset_dir:
        return Path(dataset_dir).expanduser()
    return BASE_DIR / "dataset"


DATASET_DIR = _resolve_dataset_dir()
FACE_SIZE = (200, 200)
MATCH_THRESHOLD = 100.0
CAMERA_TIMEOUT_SECONDS = 35
DETECT_STABLE_SECONDS_BASE = 0.5
SCAN_DELAY_SECONDS_BASE = 1.8
MATCH_STABLE_SECONDS_BASE = 0.5
NOT_MATCH_STABLE_SECONDS_BASE = 1.4
FPS_SMOOTHING = 0.15
RESULT_SHOW_SECONDS = 1.2
DETECTION_PRESETS = (
    {"scaleFactor": 1.2, "minNeighbors": 5, "minSize": (80, 80)},
    {"scaleFactor": 1.1, "minNeighbors": 5, "minSize": (50, 50)},
)
CAMERA_INDICES = (0, 1, 2, 3)

# OpenCV color format: BGR
COLOR_CYAN = (255, 255, 0)
COLOR_GREEN = (0, 255, 0)
COLOR_RED = (0, 0, 255)
COLOR_GRAY = (180, 180, 180)

_MODEL_CACHE: Dict[str, object] = {
    "fingerprint": None,
    "model": None,
    "label_to_identity": None,
}


def _has_face_images(path: Path) -> bool:
    if not path.exists():
        return False
    for image_path in path.rglob("*"):
        if image_path.is_file() and image_path.suffix.lower() in {".jpg", ".jpeg", ".png"}:
            return True
    return False


def _bootstrap_dataset_if_empty() -> None:
    source_dir = BASE_DIR / "dataset"
    if not source_dir.exists():
        return

    try:
        same_location = source_dir.resolve() == DATASET_DIR.resolve()
    except OSError:
        same_location = False
    if same_location:
        return

    DATASET_DIR.mkdir(parents=True, exist_ok=True)
    if _has_face_images(DATASET_DIR):
        return

    for item in source_dir.rglob("*"):
        rel = item.relative_to(source_dir)
        target = DATASET_DIR / rel
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        if item.suffix.lower() in {".jpg", ".jpeg", ".png"}:
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                shutil.copy2(item, target)


def ensure_dataset_structure() -> None:
    _bootstrap_dataset_if_empty()
    ensure_dataset_dirs(DATASET_DIR)


def _get_detector() -> cv2.CascadeClassifier:
    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    return cv2.CascadeClassifier(cascade_path)


def _is_lbph_available() -> bool:
    return hasattr(cv2, "face") and hasattr(cv2.face, "LBPHFaceRecognizer_create")


def get_camera_ui_config() -> Dict[str, object]:
    scan_box_ratio = 0.72
    min_scan_seconds = SCAN_DELAY_SECONDS_BASE
    return {
        # Primary mode for App Inventor integration.
        "camera_access_mode": "webcam",
        "capture_mode": "webcam",
        "allow_file_fallback": True,
        "fallback_capture_mode": "file_upload",
        "overlay_enabled": True,
        "scan_mode": "face_tracking_box",
        "delay_mode": "auto_by_fps",
        "match_threshold": MATCH_THRESHOLD,
        # Legacy keys kept for backward compatibility with existing App Inventor blocks.
        "scan_box_ratio": scan_box_ratio,
        "min_scan_seconds": min_scan_seconds,
        "timeout_scan_seconds": CAMERA_TIMEOUT_SECONDS,
        "detect_stable_seconds_base": DETECT_STABLE_SECONDS_BASE,
        "scan_delay_seconds_base": SCAN_DELAY_SECONDS_BASE,
        "match_stable_seconds_base": MATCH_STABLE_SECONDS_BASE,
        "not_match_stable_seconds_base": NOT_MATCH_STABLE_SECONDS_BASE,
        "camera_timeout_seconds": CAMERA_TIMEOUT_SECONDS,
        "texts": {
            "idle": "Arahkan wajah ke kamera",
            "face_detected": "Wajah terdeteksi, stabilkan posisi",
            "scanning_delay": "Scan adaptif berjalan ...",
            "scanning": "Scan adaptif berjalan ...",
            "true": "True terdeteksi",
            "true_detected": "True terdeteksi",
            "false": "False terdeteksi",
            "false_detected": "False terdeteksi",
            "success": "Wajah teridentifikasi",
            "not_match": "Wajah tidak dikenali di kamera",
            "dataset_missing": "Dataset wajah belum tersedia",
            "student_missing": "Data wajah siswa belum tersedia",
        },
    }


def _draw_overlay(
    frame: np.ndarray,
    status_text: str,
    target_name: str,
    status_color: Tuple[int, int, int],
    progress: float = 0.0,
    face_box: Optional[Tuple[int, int, int, int]] = None,
) -> np.ndarray:
    if face_box is not None and face_box[2] > 0 and face_box[3] > 0:
        x, y, w, h = face_box
        cv2.rectangle(frame, (x, y), (x + w, y + h), COLOR_CYAN, 2)

        scan_line_y = y + int((time.time() * 220) % max(1, h))
        cv2.line(frame, (x + 2, scan_line_y), (x + w - 2, scan_line_y), COLOR_CYAN, 2)

        bar_y1 = min(frame.shape[0] - 14, y + h + 8)
        bar_y2 = min(frame.shape[0] - 4, bar_y1 + 8)
        if bar_y2 > bar_y1:
            cv2.rectangle(frame, (x, bar_y1), (x + w, bar_y2), (70, 70, 70), -1)
            fill_w = int(w * max(0.0, min(1.0, progress)))
            cv2.rectangle(frame, (x, bar_y1), (x + fill_w, bar_y2), COLOR_CYAN, -1)

    cv2.putText(frame, status_text, (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.72, status_color, 2)
    cv2.putText(frame, f"Target: {target_name}", (12, 58), cv2.FONT_HERSHEY_SIMPLEX, 0.6, COLOR_GRAY, 2)
    cv2.putText(frame, "Tunggu kotak cyan muncul saat wajah terdeteksi", (12, 86), cv2.FONT_HERSHEY_SIMPLEX, 0.55, COLOR_GRAY, 1)
    return frame


def _detect_largest_face(
    gray_frame: np.ndarray,
    detector: cv2.CascadeClassifier,
) -> Tuple[bool, Tuple[int, int, int, int]]:
    for preset in DETECTION_PRESETS:
        faces = detector.detectMultiScale(gray_frame, **preset)
        if len(faces) > 0:
            return True, max(faces, key=lambda f: f[2] * f[3])
    return False, (0, 0, 0, 0)


def _predict_from_face_box(
    gray_frame: np.ndarray,
    face_box: Tuple[int, int, int, int],
    model,
    label_to_identity: Dict[int, str],
) -> Tuple[str, float]:
    x, y, w, h = face_box
    roi = gray_frame[y : y + h, x : x + w]
    roi = cv2.resize(roi, FACE_SIZE)
    pred_label, confidence = model.predict(roi)
    predicted_identity = label_to_identity.get(pred_label, "")
    return predicted_identity, float(confidence)


def _adaptive_required_frames(
    fps_estimate: float,
    base_seconds: float,
    min_frames: int,
    max_frames: int,
) -> int:
    raw = int(round(max(1.0, fps_estimate) * max(0.1, base_seconds)))
    return max(min_frames, min(max_frames, raw))


def _show_live_notice(
    cap: cv2.VideoCapture,
    detector: cv2.CascadeClassifier,
    text: str,
    target_name: str,
    seconds: float = 5.0,
) -> None:
    start = time.time()
    while time.time() - start < seconds:
        ret, frame = cap.read()
        if not ret:
            break
        frame = cv2.flip(frame, 1)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        found, face_box = _detect_largest_face(gray, detector)
        frame = _draw_overlay(
            frame,
            status_text=text,
            target_name=target_name,
            status_color=COLOR_GRAY,
            progress=0.0,
            face_box=face_box if found else None,
        )
        cv2.imshow("Kamera Absensi", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break


def _show_result_overlay(
    cap: cv2.VideoCapture,
    detector: cv2.CascadeClassifier,
    status_text: str,
    target_name: str,
    status_color: Tuple[int, int, int],
) -> None:
    end_at = time.time() + RESULT_SHOW_SECONDS
    while time.time() < end_at:
        ret, frame = cap.read()
        if not ret:
            break
        frame = cv2.flip(frame, 1)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        found, face_box = _detect_largest_face(gray, detector)
        frame = _draw_overlay(
            frame,
            status_text=status_text,
            target_name=target_name,
            status_color=status_color,
            progress=1.0,
            face_box=face_box if found else None,
        )
        cv2.imshow("Kamera Absensi", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break


def _open_camera() -> Tuple[Optional[cv2.VideoCapture], str]:
    backend_candidates = [None]
    if hasattr(cv2, "CAP_DSHOW"):
        backend_candidates.append(cv2.CAP_DSHOW)
    if hasattr(cv2, "CAP_MSMF"):
        backend_candidates.append(cv2.CAP_MSMF)

    for camera_index in CAMERA_INDICES:
        for backend in backend_candidates:
            cap = cv2.VideoCapture(camera_index) if backend is None else cv2.VideoCapture(camera_index, backend)
            if not cap.isOpened():
                cap.release()
                continue

            # Warm up a few frames because some webcams return empty frame on first read.
            for _ in range(4):
                ret, _frame = cap.read()
                if ret:
                    return cap, ""
            cap.release()

    return (
        None,
        "Kamera tidak dapat dibuka. Tutup aplikasi lain yang memakai kamera "
        "(Zoom/Meet/Camera), lalu coba lagi.",
    )


def _dataset_fingerprint() -> str:
    hasher = hashlib.sha256()
    if not DATASET_DIR.exists():
        return "empty"

    image_paths = [
        p
        for p in DATASET_DIR.rglob("*")
        if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}
    ]
    for path in sorted(image_paths):
        stat = path.stat()
        hasher.update(str(path.relative_to(DATASET_DIR)).encode("utf-8"))
        hasher.update(str(stat.st_mtime_ns).encode("utf-8"))
        hasher.update(str(stat.st_size).encode("utf-8"))
    return hasher.hexdigest() if image_paths else "empty"


def _build_model() -> Tuple[Optional[cv2.face_LBPHFaceRecognizer], Dict[int, str], cv2.CascadeClassifier]:
    if not _is_lbph_available():
        raise RuntimeError("OpenCV face module tidak tersedia. Install: pip install opencv-contrib-python")

    ensure_dataset_structure()
    detector = _get_detector()

    images = []
    labels = []
    label_to_identity: Dict[int, str] = {}
    identity_to_label: Dict[str, int] = {}
    label_idx = 0

    for class_dir in sorted(DATASET_DIR.glob("*")):
        if not class_dir.is_dir():
            continue
        class_name = class_dir.name

        for student_dir in sorted(class_dir.glob("*")):
            if not student_dir.is_dir():
                continue

            student_name = student_dir.name
            identity = f"{class_name}/{student_name}"
            student_rois = []

            for image_path in student_dir.glob("*"):
                if image_path.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
                    continue
                img = cv2.imread(str(image_path))
                if img is None:
                    continue

                gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
                found, face_box = _detect_largest_face(gray, detector)
                if not found:
                    continue

                x, y, w, h = face_box
                roi = gray[y : y + h, x : x + w]
                roi = cv2.resize(roi, FACE_SIZE)
                student_rois.append(roi)

            # Hanya registrasi identity jika ada minimal 1 sampel wajah valid.
            if not student_rois:
                continue

            identity_to_label[identity] = label_idx
            label_to_identity[label_idx] = identity
            images.extend(student_rois)
            labels.extend([label_idx] * len(student_rois))
            label_idx += 1

    if not images:
        return None, {}, detector

    model = cv2.face.LBPHFaceRecognizer_create()
    model.train(images, np.array(labels))
    return model, label_to_identity, detector


def _get_model() -> Tuple[Optional[cv2.face_LBPHFaceRecognizer], Dict[int, str], cv2.CascadeClassifier]:
    fingerprint = _dataset_fingerprint()
    if _MODEL_CACHE["fingerprint"] == fingerprint and _MODEL_CACHE["model"] is not None:
        return _MODEL_CACHE["model"], _MODEL_CACHE["label_to_identity"], _get_detector()

    model, label_to_identity, detector = _build_model()
    _MODEL_CACHE["fingerprint"] = fingerprint
    _MODEL_CACHE["model"] = model
    _MODEL_CACHE["label_to_identity"] = label_to_identity
    return model, label_to_identity, detector


def _predict_from_gray(
    gray_frame: np.ndarray,
    detector: cv2.CascadeClassifier,
    model,
    label_to_identity: Dict[int, str],
) -> Tuple[bool, str, float, Tuple[int, int, int, int]]:
    found, face_box = _detect_largest_face(gray_frame, detector)
    if not found:
        return False, "", 999.0, (0, 0, 0, 0)
    predicted_identity, confidence = _predict_from_face_box(gray_frame, face_box, model, label_to_identity)
    return True, predicted_identity, confidence, face_box


def verify_face_image(
    image: np.ndarray,
    expected_class: str,
    expected_student: str,
) -> Tuple[bool, str]:
    if not _is_lbph_available():
        return (
            False,
            "Fitur pengenalan wajah belum siap: LBPH OpenCV belum tersedia. "
            "Install ulang opencv-contrib-python yang kompatibel.",
        )

    expected_identity = f"{expected_class}/{expected_student}"
    model, label_to_identity, detector = _get_model()

    if model is None:
        return False, "Dataset wajah belum tersedia."

    known_identities = set(label_to_identity.values())
    if expected_identity not in known_identities:
        return False, "Data wajah siswa target belum tersedia di dataset."

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    found, predicted_identity, confidence, _ = _predict_from_gray(gray, detector, model, label_to_identity)
    if not found:
        return False, "Wajah tidak terdeteksi di gambar."

    if predicted_identity == expected_identity and confidence <= MATCH_THRESHOLD:
        return True, "Wajah teridentifikasi"

    return False, "Wajah tidak dikenali di kamera"


def verify_face_bytes(image_bytes: bytes, expected_class: str, expected_student: str) -> Tuple[bool, str]:
    np_buffer = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(np_buffer, cv2.IMREAD_COLOR)
    if image is None:
        return False, "File gambar tidak valid."
    return verify_face_image(image, expected_class, expected_student)


def scan_wajah(expected_student: str, expected_class: str) -> Tuple[bool, str]:
    cap, camera_message = _open_camera()
    if cap is None:
        return False, camera_message

    detector = _get_detector()

    if not _is_lbph_available():
        _show_live_notice(cap, detector, "LBPH OpenCV belum tersedia", expected_student)
        cap.release()
        cv2.destroyAllWindows()
        return (
            False,
            "Fitur pengenalan wajah belum siap: LBPH OpenCV belum tersedia. "
            "Install ulang opencv-contrib-python yang kompatibel.",
        )

    expected_identity = f"{expected_class}/{expected_student}"
    model, label_to_identity, detector = _get_model()

    if model is None:
        _show_live_notice(cap, detector, "Dataset wajah belum tersedia", expected_student)
        cap.release()
        cv2.destroyAllWindows()
        return False, "Dataset wajah belum tersedia."

    known_identities = set(label_to_identity.values())
    if expected_identity not in known_identities:
        _show_live_notice(cap, detector, "Data wajah siswa belum ada", expected_student)
        cap.release()
        cv2.destroyAllWindows()
        return False, "Data wajah siswa target belum tersedia di dataset."

    start_time = time.time()
    last_frame_time: Optional[float] = None
    fps_estimate = 24.0

    face_detect_frames = 0
    scan_frames = 0
    match_frames = 0
    not_match_frames = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        now = time.time()
        if last_frame_time is not None:
            dt = max(1e-4, now - last_frame_time)
            fps_now = max(5.0, min(60.0, 1.0 / dt))
            fps_estimate = ((1.0 - FPS_SMOOTHING) * fps_estimate) + (FPS_SMOOTHING * fps_now)
        last_frame_time = now

        frame = cv2.flip(frame, 1)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        found, face_box = _detect_largest_face(gray, detector)

        status_text = "Arahkan wajah ke kamera"
        status_color = COLOR_GRAY
        progress = 0.0
        overlay_face_box: Optional[Tuple[int, int, int, int]] = None

        if found:
            overlay_face_box = face_box
            x, y, w, h = face_box
            predicted_identity, confidence = _predict_from_face_box(gray, face_box, model, label_to_identity)
            is_match = predicted_identity == expected_identity and confidence <= MATCH_THRESHOLD

            detect_need = _adaptive_required_frames(
                fps_estimate=fps_estimate,
                base_seconds=DETECT_STABLE_SECONDS_BASE,
                min_frames=6,
                max_frames=32,
            )
            scan_need = _adaptive_required_frames(
                fps_estimate=fps_estimate,
                base_seconds=SCAN_DELAY_SECONDS_BASE,
                min_frames=6,
                max_frames=32,
            )
            match_need = _adaptive_required_frames(
                fps_estimate=fps_estimate,
                base_seconds=MATCH_STABLE_SECONDS_BASE,
                min_frames=6,
                max_frames=32,
            )
            not_match_need = _adaptive_required_frames(
                fps_estimate=fps_estimate,
                base_seconds=NOT_MATCH_STABLE_SECONDS_BASE,
                min_frames=12,
                max_frames=50,
            )

            if face_detect_frames < detect_need:
                face_detect_frames += 1
                scan_frames = 0
                match_frames = 0
                not_match_frames = 0
                remain_frames = max(0, detect_need - face_detect_frames)
                remain_seconds = remain_frames / max(1.0, fps_estimate)
                status_text = f"Wajah terdeteksi, stabilkan {remain_seconds:.1f} detik"
                status_color = COLOR_GRAY
            else:
                scan_frames += 1
                progress = min(1.0, scan_frames / max(1, scan_need))
                if scan_frames < scan_need:
                    match_frames = 0
                    not_match_frames = 0
                    remain_frames = max(0, scan_need - scan_frames)
                    remain_seconds = remain_frames / max(1.0, fps_estimate)
                    status_text = f"Scan adaptif berjalan {remain_seconds:.1f} detik..."
                    status_color = COLOR_GRAY
                else:
                    if is_match:
                        not_match_frames = 0
                        match_frames += 1
                        if match_frames < match_need:
                            remain_frames = max(0, match_need - match_frames)
                            remain_seconds = remain_frames / max(1.0, fps_estimate)
                            status_text = f"True terdeteksi, tahan {remain_seconds:.1f} detik"
                            status_color = COLOR_GREEN
                        else:
                            _show_result_overlay(cap, detector, "Wajah teridentifikasi", expected_student, COLOR_GREEN)
                            cap.release()
                            cv2.destroyAllWindows()
                            return True, "Wajah teridentifikasi"
                    else:
                        match_frames = 0
                        not_match_frames += 1
                        if not_match_frames < not_match_need:
                            remain_frames = max(0, not_match_need - not_match_frames)
                            remain_seconds = remain_frames / max(1.0, fps_estimate)
                            status_text = f"False terdeteksi, validasi {remain_seconds:.1f} detik"
                            status_color = COLOR_RED
                        else:
                            _show_result_overlay(cap, detector, "Wajah tidak dikenali di kamera", expected_student, COLOR_RED)
                            cap.release()
                            cv2.destroyAllWindows()
                            return False, "Wajah tidak dikenali di kamera"

            cv2.putText(
                frame,
                f"Confidence: {confidence:.1f}",
                (x, max(18, y - 8)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                COLOR_CYAN,
                1,
            )
        else:
            face_detect_frames = 0
            scan_frames = 0
            match_frames = 0
            not_match_frames = 0

        frame = _draw_overlay(
            frame,
            status_text=status_text,
            target_name=expected_student,
            status_color=status_color,
            progress=progress,
            face_box=overlay_face_box,
        )
        cv2.imshow("Kamera Absensi", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            cap.release()
            cv2.destroyAllWindows()
            return False, "Scan dibatalkan."

        if time.time() - start_time > CAMERA_TIMEOUT_SECONDS:
            cap.release()
            cv2.destroyAllWindows()
            return False, "Waktu scan habis. Silakan ulangi scan wajah."

    cap.release()
    cv2.destroyAllWindows()
    return False, "Terjadi gangguan saat membaca kamera."
