import json
import os
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np


def _ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def _detect_faces(gray_img: np.ndarray) -> List[Tuple[int, int, int, int]]:
    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    face_cascade = cv2.CascadeClassifier(cascade_path)
    faces = face_cascade.detectMultiScale(gray_img, scaleFactor=1.2, minNeighbors=5, minSize=(60, 60))
    return [(int(x), int(y), int(w), int(h)) for (x, y, w, h) in faces]


def _load_images_for_class(class_dir: str) -> List[np.ndarray]:
    images: List[np.ndarray] = []
    for f in os.listdir(class_dir):
        if not f.lower().endswith((".jpg", ".jpeg", ".png")):
            continue
        path = os.path.join(class_dir, f)
        img = cv2.imread(path)
        if img is None:
            continue
        images.append(img)
    return images


def _prepare_face(img_bgr: np.ndarray, size: Tuple[int, int] = (200, 200)) -> Optional[np.ndarray]:
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    faces = _detect_faces(gray)
    if faces:
        x, y, w, h = faces[0]
        face = gray[y : y + h, x : x + w]
    else:
        # assume already cropped face or fallback
        face = gray
    try:
        face_resized = cv2.resize(face, size, interpolation=cv2.INTER_CUBIC)
        return face_resized
    except Exception:
        return None


def train_lbph(
    dataset_root: str,
    model_dir: str,
    *,
    face_size: Tuple[int, int] = (200, 200),
    lbph_radius: int = 1,
    lbph_neighbors: int = 8,
    lbph_grid_x: int = 8,
    lbph_grid_y: int = 8,
    threshold: float = 70.0,
) -> Dict[str, object]:
    _ensure_dir(model_dir)
    classes = sorted([d for d in os.listdir(dataset_root) if os.path.isdir(os.path.join(dataset_root, d))])
    if not classes:
        return {"ok": False, "message": "No classes found", "classes": [], "images": 0}

    X: List[np.ndarray] = []
    y: List[int] = []
    label_map: Dict[str, int] = {}
    next_label = 0
    total_images = 0

    for cls in classes:
        class_path = os.path.join(dataset_root, cls)
        imgs = _load_images_for_class(class_path)
        for img in imgs:
            face = _prepare_face(img, size=face_size)
            if face is None:
                continue
            X.append(face)
            if cls not in label_map:
                label_map[cls] = next_label
                next_label += 1
            y.append(label_map[cls])
            total_images += 1

    if not X:
        return {"ok": False, "message": "No usable images", "classes": classes, "images": 0}

    recognizer = cv2.face.LBPHFaceRecognizer_create(lbph_radius, lbph_neighbors, lbph_grid_x, lbph_grid_y)
    recognizer.train(X, np.array(y))

    model_path = os.path.join(model_dir, "lbph_model.xml")
    recognizer.write(model_path)

    labels_path = os.path.join(model_dir, "labels.json")
    with open(labels_path, "w", encoding="utf-8") as f:
        json.dump({
            "label_map": label_map,
            "trained_at": datetime.utcnow().isoformat() + "Z",
            "params": {
                "face_size": list(face_size),
                "lbph_radius": lbph_radius,
                "lbph_neighbors": lbph_neighbors,
                "lbph_grid_x": lbph_grid_x,
                "lbph_grid_y": lbph_grid_y,
                "threshold": threshold,
            }
        }, f)

    return {
        "ok": True,
        "message": "trained",
        "classes": classes,
        "label_map": label_map,
        "images": total_images,
        "model_path": model_path,
    }


def load_lbph(model_dir: str):
    model_path = os.path.join(model_dir, "lbph_model.xml")
    labels_path = os.path.join(model_dir, "labels.json")
    if not (os.path.isfile(model_path) and os.path.isfile(labels_path)):
        return None, None
    recognizer = cv2.face.LBPHFaceRecognizer_create()
    recognizer.read(model_path)
    with open(labels_path, "r", encoding="utf-8") as f:
        meta = json.load(f)
    label_map = meta.get("label_map", {})
    inv_map = {v: k for k, v in label_map.items()}
    params = (meta.get("params") or {})
    return recognizer, inv_map, params


def _distance_to_confidence(distance: float, threshold: float) -> float:
    # Map distance (0..~100+) to confidence (0..100). Lower distance -> higher confidence.
    # Simple linear mapping using threshold as 50% pivot.
    if threshold <= 0:
        return 0.0
    conf = 1.0 - (distance / (threshold * 2.0))
    return float(max(0.0, min(1.0, conf)) * 100.0)


def predict_lbph(img_bgr: np.ndarray, model_dir: str, threshold: Optional[float] = None) -> Dict[str, object]:
    recognizer, inv_map, params = load_lbph(model_dir)
    if recognizer is None:
        return {"ok": False, "message": "model not trained"}
    default_thr = float((params or {}).get("threshold", 70.0))
    thr = float(threshold if threshold is not None else default_thr)

    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    boxes = _detect_faces(gray)
    results: List[Dict[str, object]] = []
    for (x, y, w, h) in boxes:
        face = gray[y:y+h, x:x+w]
        try:
            face = cv2.resize(face, tuple((params.get("face_size") or [200, 200])))
        except Exception:
            face = cv2.resize(face, (200, 200))
        label_id, distance = recognizer.predict(face)
        name = inv_map.get(label_id, "unknown")
        recognized = distance <= thr
        conf = _distance_to_confidence(distance, thr)
        results.append({
            "bbox": [int(x), int(y), int(w), int(h)],
            "label": name if recognized else "unknown",
            "distance": float(distance),
            "confidence": float(conf),
        })
    return {"ok": True, "threshold": thr, "faces": results}


def train_lbph_yield(
    dataset_root: str,
    model_dir: str,
    *,
    face_size: Tuple[int, int] = (200, 200),
    lbph_radius: int = 1,
    lbph_neighbors: int = 8,
    lbph_grid_x: int = 8,
    lbph_grid_y: int = 8,
    threshold: float = 70.0,
):
    os.makedirs(model_dir, exist_ok=True)
    classes = sorted([d for d in os.listdir(dataset_root) if os.path.isdir(os.path.join(dataset_root, d))])
    yield {"stage": "init", "classes": classes}
    if not classes:
        yield {"stage": "error", "message": "No classes found"}
        return

    # enumerate files
    samples: List[Tuple[str, str]] = []
    for cls in classes:
        class_path = os.path.join(dataset_root, cls)
        for f in os.listdir(class_path):
            if f.lower().endswith((".jpg", ".jpeg", ".png")):
                samples.append((cls, os.path.join(class_path, f)))

    total = len(samples)
    yield {"stage": "scan", "total": total}
    if total == 0:
        yield {"stage": "error", "message": "No usable images"}
        return

    X: List[np.ndarray] = []
    y: List[int] = []
    label_map: Dict[str, int] = {}
    next_label = 0

    for idx, (cls, path) in enumerate(samples, start=1):
        img = cv2.imread(path)
        if img is None:
            yield {"stage": "load_error", "file": path}
            continue
        face = _prepare_face(img, size=face_size)
        if face is None:
            yield {"stage": "skip", "file": path}
            continue
        X.append(face)
        if cls not in label_map:
            label_map[cls] = next_label
            next_label += 1
        y.append(label_map[cls])
        yield {"stage": "prepare", "idx": idx, "total": total}

    if not X:
        yield {"stage": "error", "message": "No usable images after preprocessing"}
        return

    yield {"stage": "train", "samples": len(X), "classes": len(label_map)}
    recognizer = cv2.face.LBPHFaceRecognizer_create(lbph_radius, lbph_neighbors, lbph_grid_x, lbph_grid_y)
    recognizer.train(X, np.array(y))
    model_path = os.path.join(model_dir, "lbph_model.xml")
    recognizer.write(model_path)
    labels_path = os.path.join(model_dir, "labels.json")
    with open(labels_path, "w", encoding="utf-8") as f:
        json.dump({
            "label_map": label_map,
            "trained_at": datetime.utcnow().isoformat() + "Z",
            "params": {
                "face_size": list(face_size),
                "lbph_radius": lbph_radius,
                "lbph_neighbors": lbph_neighbors,
                "lbph_grid_x": lbph_grid_x,
                "lbph_grid_y": lbph_grid_y,
                "threshold": threshold,
            }
        }, f)
    yield {"stage": "done", "model_path": model_path, "labels": label_map}
