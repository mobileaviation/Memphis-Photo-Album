"""Download the local ONNX models used for face detection and matching.

Run from anywhere:  python backend/scripts/download_face_models.py

Models are fetched once, verified by SHA-256 and stored in ``FACE_MODEL_DIR``
(``backend/models`` by default). They are gitignored: no model binary is part of
the repository or of a deployment artifact. Recognition stays on-device; no
image ever leaves the server.

The downloader only needs the Python standard library. It uses HTTPS with the
system CA store (or certifi when available), retries transient failures, and
falls back to ``curl``/``wget`` when Python cannot reach the host (common behind
proxies, TLS inspection or broken IPv6). Set ``FACE_MODEL_BASE_URL`` to a mirror
if GitHub is blocked entirely:

    FACE_MODEL_BASE_URL=https://mirror.example.com/opencv_zoo/main/ \
        python backend/scripts/download_face_models.py
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
# The models live in Git LFS. GitHub's /raw/ endpoint resolves LFS files; the
# raw.githubusercontent.com host serves a 131-byte pointer instead.
DEFAULT_BASE_URL = "https://github.com/opencv/opencv_zoo/raw/main/"
GITHUB_RAW_BASE = "https://raw.githubusercontent.com/opencv/opencv_zoo/main/"
GITHUB_MEDIA_BASE = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/"
LFS_POINTER = b"version https://git-lfs.github.com/spec/v1"
USER_AGENT = "MeMenTos-face-models/1.0 (+https://github.com/mobileaviation/Memphis-Photo-Album)"

# Local name: (path below FACE_MODEL_BASE_URL, SHA-256, exact size in bytes)
MODELS = {
    "face_detection_yunet_2023mar.onnx": (
        "models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
        232589,
    ),
    "face_recognition_sface_2021dec.onnx": (
        "models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
        38696353,
    ),
}


def load_env_file() -> None:
    """Read FACE_* overrides from backend/.env without importing dotenv."""
    path = BACKEND_DIR / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key in ("FACE_MODEL_DIR", "FACE_MODEL_BASE_URL"):
            os.environ.setdefault(key, value.strip().strip("\"'"))


def model_dir() -> Path:
    """Resolve FACE_MODEL_DIR the same way app.config does, without importing it."""
    path = Path(os.getenv("FACE_MODEL_DIR", str(BACKEND_DIR / "models")))
    return path if path.is_absolute() else (BACKEND_DIR / path).resolve()


def base_url(override: str | None = None) -> str:
    value = override or os.getenv("FACE_MODEL_BASE_URL") or DEFAULT_BASE_URL
    return value.rstrip("/") + "/"


def digest(path: Path) -> str:
    checksum = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def is_lfs_pointer(path: Path) -> bool:
    try:
        with path.open("rb") as source:
            return source.read(len(LFS_POINTER)) == LFS_POINTER
    except OSError:
        return False


def _ssl_context():
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _download_urllib(url: str, destination: Path) -> None:
    request = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/octet-stream",
    })
    last_error = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60, context=_ssl_context()) as response, \
                    destination.open("wb") as output:
                total = int(response.headers.get("Content-Length") or 0)
                written, step = 0, -1
                while chunk := response.read(1024 * 1024):
                    output.write(chunk)
                    written += len(chunk)
                    if total:
                        percent = written * 100 // total
                        if percent // 25 != step:
                            step = percent // 25
                            print(f"        {min(percent, 100)}%", flush=True)
            return
        except Exception as exc:
            last_error = exc
            destination.unlink(missing_ok=True)
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"urllib: {last_error}")


def _download_tool(url: str, destination: Path, command: list[str]) -> None:
    try:
        subprocess.run([*command, "-o" if command[0] == "curl" else "-O", str(destination), url],
                       check=True, timeout=900)
    except Exception as exc:
        destination.unlink(missing_ok=True)
        raise RuntimeError(f"{command[0]}: {exc}")


def fetch(url: str, destination: Path) -> None:
    """Download with urllib, then curl (IPv4 too), then wget. Stdlib only."""
    attempts = [("python", lambda: _download_urllib(url, destination))]
    if shutil.which("curl"):
        curl = ["curl", "-fL", "--retry", "2", "--connect-timeout", "30", "--max-time", "900",
                "-A", USER_AGENT]
        attempts.append(("curl", lambda: _download_tool(url, destination, curl)))
        attempts.append(("curl -4", lambda: _download_tool(url, destination, [*curl, "-4"])))
    if shutil.which("wget"):
        attempts.append(("wget", lambda: _download_tool(
            url, destination, ["wget", "-q", "--tries=2", "--timeout=60"])))
    errors = []
    for label, attempt in attempts:
        try:
            attempt()
            return
        except Exception as exc:
            errors.append(f"{label}: {exc}")
    raise RuntimeError("; ".join(errors))


def install(directory: Path, name: str, path: str, expected: str, size: int,
            base: str, force: bool) -> None:
    target = directory / name
    valid = target.is_file() and target.stat().st_size == size and digest(target) == expected
    if valid and not force:
        print(f"OK      {target}")
        return
    urls = [urllib.parse.urljoin(base, path)]
    if base.rstrip("/") in (DEFAULT_BASE_URL.rstrip("/"), GITHUB_RAW_BASE.rstrip("/")):
        urls.append(urllib.parse.urljoin(GITHUB_MEDIA_BASE, path))
    if target.exists() and not valid:
        print(f"REPLACE {target} (existing file failed verification)")
    print(f"GET     {name} ({size // 1024} KiB)", flush=True)
    partial = target.with_name(target.name + ".part")
    errors = []
    for url in urls:
        try:
            fetch(url, partial)
        except Exception as exc:
            partial.unlink(missing_ok=True)
            errors.append(f"{url}: {exc}")
            continue
        if is_lfs_pointer(partial):
            partial.unlink(missing_ok=True)
            errors.append(f"{url}: received a Git LFS pointer instead of the model")
            continue
        if partial.stat().st_size != size or digest(partial) != expected:
            partial.unlink(missing_ok=True)
            errors.append(f"{url}: checksum mismatch (intercepted or truncated download)")
            continue
        partial.replace(target)
        print(f"OK      {target}")
        return
    raise SystemExit(
        f"Download failed for {name}.\n" + "\n".join(errors) + "\n"
        "Check outbound HTTPS access, proxy settings and CA certificates. "
        "You can set FACE_MODEL_BASE_URL to a reachable mirror, or copy the "
        f"file to {target} manually and run this script with --check."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--force", action="store_true", help="re-download valid files")
    parser.add_argument("--check", action="store_true", help="only verify installed models")
    parser.add_argument("--base-url", help="mirror root (overrides FACE_MODEL_BASE_URL)")
    args = parser.parse_args()
    load_env_file()
    directory = model_dir()
    directory.mkdir(parents=True, exist_ok=True)
    base = base_url(args.base_url)
    missing = []
    for name, (path, expected, size) in MODELS.items():
        target = directory / name
        if args.check:
            if not target.is_file():
                missing.append(name)
            elif target.stat().st_size != size or digest(target) != expected:
                missing.append(f"{name} (checksum)")
            else:
                print(f"OK      {target}")
            continue
        install(directory, name, path, expected, size, base, args.force)
    if missing:
        print("Missing or invalid: " + ", ".join(missing))
        raise SystemExit(1)
    print("Face models ready. Restart the API to backfill embeddings.")


if __name__ == "__main__":
    main()
