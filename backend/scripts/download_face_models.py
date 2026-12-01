"""Download the local ONNX models used for face detection and matching.

Run from anywhere:  python backend/scripts/download_face_models.py

Models are fetched once, verified by SHA-256 and stored in ``FACE_MODEL_DIR``
(``backend/models`` by default). They are gitignored: no model binary is part of
the repository or of a deployment artifact. Recognition stays on-device; no
image ever leaves the server.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import urllib.request
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent

MODELS = {
    "face_detection_yunet_2023mar.onnx": (
        "https://raw.githubusercontent.com/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
        232589,
    ),
    "face_recognition_sface_2021dec.onnx": (
        "https://raw.githubusercontent.com/opencv/opencv_zoo/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
        38696353,
    ),
}


def model_dir() -> Path:
    """Resolve FACE_MODEL_DIR the same way app.config does, without importing it."""
    path = Path(os.getenv("FACE_MODEL_DIR", str(BACKEND_DIR / "models")))
    return path if path.is_absolute() else (BACKEND_DIR / path).resolve()


def digest(path: Path) -> str:
    checksum = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def install(directory: Path, name: str, url: str, expected: str, size: int, force: bool) -> None:
    target = directory / name
    if target.is_file() and target.stat().st_size == size and digest(target) == expected:
        print(f"OK      {target}")
        return
    if target.is_file() and not force:
        print(f"MISMATCH {target} (delete it or pass --force)")
        raise SystemExit(1)
    print(f"GET     {name} ({size // 1024} KiB)")
    partial = target.with_suffix(target.suffix + ".part")
    with urllib.request.urlopen(url, timeout=120) as response, partial.open("wb") as output:
        while chunk := response.read(1024 * 1024):
            output.write(chunk)
    if partial.stat().st_size != size or digest(partial) != expected:
        partial.unlink(missing_ok=True)
        raise SystemExit(f"Checksum mismatch for {name}; download aborted.")
    partial.replace(target)
    print(f"OK      {target}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="replace existing files")
    parser.add_argument("--check", action="store_true", help="only verify installed models")
    args = parser.parse_args()
    directory = model_dir()
    directory.mkdir(parents=True, exist_ok=True)
    missing = []
    for name, (url, expected, size) in MODELS.items():
        target = directory / name
        if args.check:
            if not target.is_file():
                missing.append(name)
            elif target.stat().st_size != size or digest(target) != expected:
                missing.append(f"{name} (checksum)")
            else:
                print(f"OK      {target}")
            continue
        install(directory, name, url, expected, size, args.force)
    if missing:
        print("Missing or invalid: " + ", ".join(missing))
        raise SystemExit(1)
    print("Face models ready. Restart the API to backfill embeddings.")


if __name__ == "__main__":
    main()
