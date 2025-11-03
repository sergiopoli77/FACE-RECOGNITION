import base64
import io
import os
import re
from datetime import datetime
from typing import List, Dict

import cv2
import numpy as np
from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
    send_from_directory,
)

from . import bp
from ...services.recognizer import train_lbph, predict_lbph, train_lbph_yield


SAFE_NAME = re.compile(r"[^A-Za-z0-9_-]+")


def sanitize_name(name: str) -> str:
    return SAFE_NAME.sub("_", name.strip())[:64]


def classes_dir() -> str:
    base = current_app.config["DATA_DIR"]
    path = os.path.join(base, "classes")
    os.makedirs(path, exist_ok=True)
    return path


def list_classes() -> List[str]:
    root = classes_dir()
    return sorted([d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d))])


@bp.get("/")
def dashboard():
    return render_template("dataset/dashboard.html", classes=list_classes())


@bp.post("/classes")
def add_class():
    name = request.form.get("name") or (request.json or {}).get("name")
    if not name:
        abort(400, "name is required")
    safe = sanitize_name(name)
    path = os.path.join(classes_dir(), safe)
    os.makedirs(path, exist_ok=True)
    if request.accept_mimetypes.best == "application/json":
        return jsonify(ok=True, name=safe)
    flash(f"Kelas '{safe}' dibuat.")
    return redirect(url_for("dataset.dashboard"))


@bp.post("/classes/<name>/delete")
def delete_class(name: str):
    safe = sanitize_name(name)
    path = os.path.join(classes_dir(), safe)
    if not os.path.isdir(path):
        abort(404)
    # Remove files then directory
    for root, _, files in os.walk(path, topdown=False):
        for f in files:
            try:
                os.remove(os.path.join(root, f))
            except OSError:
                pass
        try:
            os.rmdir(root)
        except OSError:
            pass
    if request.accept_mimetypes.best == "application/json":
        return jsonify(ok=True, name=safe)
    flash(f"Kelas '{safe}' dihapus.")
    return redirect(url_for("dataset.dashboard"))


@bp.get("/capture/<name>")
def capture_view(name: str):
    safe = sanitize_name(name)
    if safe not in list_classes():
        abort(404)
    return render_template("dataset/capture.html", class_name=safe)


def decode_base64_image(data_url: str) -> np.ndarray:
    # expected format: data:image/png;base64,XXXX
    if not data_url.startswith("data:"):
        raise ValueError("Invalid data URL")
    try:
        header, b64 = data_url.split(",", 1)
    except ValueError as e:
        raise ValueError("Invalid data URL") from e
    raw = base64.b64decode(b64)
    arr = np.frombuffer(raw, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Cannot decode image")
    return img


def detect_faces(image_bgr: np.ndarray) -> List[tuple[int, int, int, int]]:
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    face_cascade = cv2.CascadeClassifier(cascade_path)
    faces = face_cascade.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=5, minSize=(60, 60))
    return [(int(x), int(y), int(w), int(h)) for (x, y, w, h) in faces]


@bp.post("/upload")
def upload_image():
    payload = request.get_json(silent=True) or {}
    data_url = payload.get("image")
    class_name = sanitize_name(payload.get("class") or "")
    save_face_crops = bool(payload.get("faces_only", False))
    if not data_url or not class_name:
        abort(400, "image and class required")

    # Ensure class dir exists
    class_dir = os.path.join(classes_dir(), class_name)
    os.makedirs(class_dir, exist_ok=True)

    try:
        frame = decode_base64_image(data_url)
    except ValueError as e:
        abort(400, str(e))

    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S_%f")
    saved_files: List[str] = []

    if save_face_crops:
        boxes = detect_faces(frame)
        if not boxes:
            # fallback: save full frame if no faces
            save_face_crops = False
        else:
            idx = 0
            for (x, y, w, h) in boxes:
                crop = frame[y : y + h, x : x + w]
                fname = f"{class_name}_{ts}_face{idx}.jpg"
                fpath = os.path.join(class_dir, fname)
                cv2.imwrite(fpath, crop)
                saved_files.append(fname)
                idx += 1

    if not save_face_crops:
        fname = f"{class_name}_{ts}.jpg"
        fpath = os.path.join(class_dir, fname)
        cv2.imwrite(fpath, frame)
        saved_files.append(fname)

    return jsonify(ok=True, files=saved_files)


@bp.get("/api/classes")
def api_list_classes():
    return jsonify(classes=list_classes())


def list_images_for_class(class_name: str, limit: int = 24) -> Dict[str, object]:
    root = os.path.join(classes_dir(), class_name)
    if not os.path.isdir(root):
        return {"name": class_name, "count": 0, "files": []}
    files = [f for f in os.listdir(root) if os.path.isfile(os.path.join(root, f)) and f.lower().endswith((".jpg", ".jpeg", ".png"))]
    files.sort(reverse=True)
    recent = files[:limit]
    return {
        "name": class_name,
        "count": len(files),
        "files": [
            {
                "name": f,
                "url": url_for("dataset.file", name=class_name, filename=f),
            }
            for f in recent
        ],
    }


@bp.get("/api/classes/details")
def api_class_details():
    data = [list_images_for_class(c) for c in list_classes()]
    return jsonify(classes=data)


@bp.get("/files/<name>/<path:filename>")
def file(name: str, filename: str):
    safe = sanitize_name(name)
    directory = os.path.join(classes_dir(), safe)
    if not os.path.isdir(directory):
        abort(404)
    return send_from_directory(directory, filename)


@bp.post("/api/train")
def api_train():
    dataset_root = classes_dir()
    model_dir = os.path.join(current_app.config["DATA_DIR"], "models")
    os.makedirs(model_dir, exist_ok=True)
    payload = request.get_json(silent=True) or {}
    result = train_lbph(
        dataset_root,
        model_dir,
        face_size=tuple(payload.get("face_size", [200, 200])),
        lbph_radius=int(payload.get("lbph_radius", 1)),
        lbph_neighbors=int(payload.get("lbph_neighbors", 8)),
        lbph_grid_x=int(payload.get("lbph_grid_x", 8)),
        lbph_grid_y=int(payload.get("lbph_grid_y", 8)),
        threshold=float(payload.get("threshold", 70.0)),
    )
    return jsonify(result)


@bp.post("/api/predict")
def api_predict():
    payload = request.get_json(silent=True) or {}
    data_url = payload.get("image")
    threshold = payload.get("threshold")
    if not data_url:
        abort(400, "image is required")
    try:
        frame = decode_base64_image(data_url)
    except ValueError as e:
        abort(400, str(e))
    model_dir = os.path.join(current_app.config["DATA_DIR"], "models")
    result = predict_lbph(frame, model_dir, threshold=threshold)
    return jsonify(result)


@bp.get("/api/train_stream")
def api_train_stream():
    from flask import Response

    dataset_root = classes_dir()
    model_dir = os.path.join(current_app.config["DATA_DIR"], "models")
    os.makedirs(model_dir, exist_ok=True)

    def to_int(name, default):
        try:
            return int(request.args.get(name, default))
        except Exception:
            return default

    def to_float(name, default):
        try:
            return float(request.args.get(name, default))
        except Exception:
            return default

    # parse params from query
    fs_w = to_int("face_w", 200)
    fs_h = to_int("face_h", 200)
    radius = to_int("lbph_radius", 1)
    neighbors = to_int("lbph_neighbors", 8)
    grid_x = to_int("lbph_grid_x", 8)
    grid_y = to_int("lbph_grid_y", 8)
    threshold = to_float("threshold", 70.0)

    def gen():
        import json as _json

        def send(obj):
            yield f"data: {_json.dumps(obj)}\n\n"

        for msg in train_lbph_yield(
            dataset_root,
            model_dir,
            face_size=(fs_w, fs_h),
            lbph_radius=radius,
            lbph_neighbors=neighbors,
            lbph_grid_x=grid_x,
            lbph_grid_y=grid_y,
            threshold=threshold,
        ):
            yield from send(msg)

    return Response(gen(), mimetype="text/event-stream")
