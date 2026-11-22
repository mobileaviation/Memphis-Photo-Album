"""First-run seeding: admin account, demo albums, categories and artwork."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from .media import make_memphis_art, store_image
from .models import Album, Category, Photo, User
from .security import hash_password

log = logging.getLogger("photoalbum.seed")

DEMO_PHOTOS = [
    ("Neon Crossing", "City Lights", "neon, night, city", "Late-night signage on the walk home."),
    ("Midnight Grid", "City Lights", "city, geometry", "Windows repeating into the dark."),
    ("Salt & Sun", "Coastline", "coast, summer", "A bright afternoon by the water."),
    ("Boardwalk Shapes", "Coastline", "coast, shapes", "Shadows cutting across the boardwalk."),
    ("Wild Things", "Wild Things", "nature, wild", "A study in bold shapes and instincts."),
    ("Fern Study", "Botanicals", "plants, green", "Close-up texture from the greenhouse."),
    ("Bloom No. 5", "Botanicals", "flowers, color", "The fifth bloom of the season."),
    ("Studio Portrait", "Portraits", "studio, portrait", "One light, one chair, one mood."),
    ("Blue Mood", "Portraits", "studio, blue", "An experiment with cool light."),
    ("Color Study 01", "Color Studies", "color, abstract", "Palette exercise on a rainy day."),
    ("Color Study 02", "Color Studies", "color, abstract", "Round two with warmer tones."),
    ("Sunday Shapes", None, "abstract, sunday", "Loose shapes for a slow Sunday."),
]

STUDIO_PHOTOS = [
    ("Backdrop Test", "Behind the Scenes", "studio, test", "Checking the new paper backdrop."),
    ("Gel Experiment", "Experiments", "light, color", "Two gels, one very patient model."),
    ("Contact Sheet", "Experiments", "film, process", "Frames from the first roll."),
]


def _seed_album_photos(db: Session, album: Album, uploader: User) -> None:
    categories = {
        category.name: category
        for category in db.query(Category).filter(Category.album_id == album.id).all()
    }
    now = datetime.utcnow()
    for index, (title, category_name, tags, description) in enumerate(DEMO_PHOTOS, start=1):
        data = make_memphis_art(seed=album.id * 100 + index)
        stored = store_image(data, album.id, f"{title.lower().replace(' ', '-')}.jpg")
        stored["taken_at"] = now - timedelta(days=index * 3, hours=index)
        photo = Photo(
            album_id=album.id,
            category_id=categories[category_name].id if category_name in categories else None,
            uploaded_by=uploader.id,
            title=title,
            description=description,
            tags=tags,
            created_at=now - timedelta(days=index),
            updated_at=now - timedelta(days=index),
            **stored,
        )
        db.add(photo)


def _seed_studio_photos(db: Session, album: Album, uploader: User) -> None:
    categories = {
        category.name: category
        for category in db.query(Category).filter(Category.album_id == album.id).all()
    }
    now = datetime.utcnow()
    for index, (title, category_name, tags, description) in enumerate(STUDIO_PHOTOS, start=1):
        data = make_memphis_art(seed=album.id * 200 + index)
        stored = store_image(data, album.id, f"{title.lower().replace(' ', '-')}.jpg")
        stored["taken_at"] = now - timedelta(days=index * 2)
        photo = Photo(
            album_id=album.id,
            category_id=categories[category_name].id if category_name in categories else None,
            uploaded_by=uploader.id,
            title=title,
            description=description,
            tags=tags,
            created_at=now - timedelta(days=index),
            updated_at=now - timedelta(days=index),
            **stored,
        )
        db.add(photo)


def seed_database(db: Session) -> None:
    if db.query(User).count() > 0:
        return

    log.info("Empty database detected - creating demo content.")

    admin = User(
        username="admin",
        email="admin@memphis.local",
        display_name="Rita Admin",
        password_hash=hash_password("Admin123!"),
        role="admin",
        is_active=True,
    )
    db.add(admin)
    db.flush()

    album_one = Album(
        name="Memphis Moments",
        slug="memphis-moments",
        description="A shared album for bright colors, bold shapes and everyday adventures.",
        accent="pink",
        created_by=admin.id,
    )
    album_two = Album(
        name="Studio Sessions",
        slug="studio-sessions",
        description="Behind-the-scenes experiments from the studio.",
        accent="blue",
        created_by=admin.id,
    )
    db.add_all([album_one, album_two])
    db.flush()

    member = User(
        username="mia",
        email="mia@memphis.local",
        display_name="Mia Member",
        password_hash=hash_password("Member123!"),
        role="editor",
        album_id=album_one.id,
        is_active=True,
    )
    viewer = User(
        username="vic",
        email="vic@memphis.local",
        display_name="Vic Viewer",
        password_hash=hash_password("Viewer123!"),
        role="viewer",
        album_id=album_one.id,
        is_active=True,
    )
    studio_viewer = User(
        username="sam",
        email="sam@memphis.local",
        display_name="Sam Studio",
        password_hash=hash_password("Viewer123!"),
        role="viewer",
        album_id=album_two.id,
        is_active=True,
    )
    db.add_all([member, viewer, studio_viewer])
    db.flush()

    travel = Category(album_id=album_one.id, name="Travel", sort_order=1, created_by=admin.id)
    nature = Category(album_id=album_one.id, name="Nature", sort_order=2, created_by=admin.id)
    studio = Category(album_id=album_one.id, name="Studio", sort_order=3, created_by=admin.id)
    db.add_all([travel, nature, studio])
    db.flush()

    db.add_all(
        [
            Category(album_id=album_one.id, parent_id=travel.id, name="City Lights", sort_order=1, created_by=admin.id),
            Category(album_id=album_one.id, parent_id=travel.id, name="Coastline", sort_order=2, created_by=admin.id),
            Category(album_id=album_one.id, parent_id=nature.id, name="Wild Things", sort_order=1, created_by=admin.id),
            Category(album_id=album_one.id, parent_id=nature.id, name="Botanicals", sort_order=2, created_by=admin.id),
            Category(album_id=album_one.id, parent_id=studio.id, name="Portraits", sort_order=1, created_by=admin.id),
            Category(album_id=album_one.id, parent_id=studio.id, name="Color Studies", sort_order=2, created_by=admin.id),
        ]
    )
    behind = Category(album_id=album_two.id, name="Behind the Scenes", sort_order=1, created_by=admin.id)
    experiments = Category(album_id=album_two.id, name="Experiments", sort_order=2, created_by=admin.id)
    db.add_all([behind, experiments])
    db.commit()

    _seed_album_photos(db, album_one, admin)
    _seed_studio_photos(db, album_two, admin)
    db.commit()
    log.info("Demo content ready. Sign in with admin / Admin123! to get started.")
