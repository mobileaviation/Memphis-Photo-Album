"""Start the API server.

The project ships its Python dependencies in ``backend/vendor`` so it can run
without touching the global Python environment. ``pip install -r requirements.txt``
also works if you prefer a normal environment.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
VENDOR = BASE_DIR / "vendor"
if VENDOR.is_dir():
    sys.path.insert(0, str(VENDOR))

import uvicorn  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Memphis Photo Album API")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()

    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        app_dir=str(BASE_DIR),
    )


if __name__ == "__main__":
    main()
