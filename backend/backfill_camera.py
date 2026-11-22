"""Fill missing camera EXIF fields from existing originals; never overwrite known values."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))

from PIL import Image
from app.database import SessionLocal, engine
from app.media import _parse_exif_camera, absolute_media_path
from app.migrations import upgrade_schema
from app.models import Photo


def main():
    upgrade_schema(engine)
    updated = 0
    skipped = 0
    with SessionLocal() as db:
        for photo in db.query(Photo).yield_per(100):
            try:
                with Image.open(absolute_media_path(photo.storage_key)) as image:
                    camera = _parse_exif_camera(image)
                changed = False
                for name, value in camera.items():
                    if value is not None and getattr(photo, name) is None:
                        setattr(photo, name, value)
                        changed = True
                if changed:
                    updated += 1
            except (OSError, ValueError):
                skipped += 1
        db.commit()
    print(f"Updated camera metadata for {updated} photos; skipped {skipped} unreadable originals.")


if __name__ == "__main__":
    main()
