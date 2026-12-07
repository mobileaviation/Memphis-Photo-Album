"""Small, additive schema upgrades for existing MariaDB installations."""
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


def upgrade_schema(engine: Engine) -> None:
    columns = {column["name"] for column in inspect(engine).get_columns("photos")}
    with engine.begin() as connection:
        for name, sql_type in {
            "latitude": "DOUBLE", "longitude": "DOUBLE", "iso": "INTEGER",
            "exposure_time": "DOUBLE", "aperture": "DOUBLE", "lens": "VARCHAR(255)",
            "motion_storage_key": "VARCHAR(255)", "motion_display_key": "VARCHAR(255)", "motion_original_name": "VARCHAR(255)",
            "duration_seconds": "DOUBLE",
            "source_author": "VARCHAR(255)",
        }.items():
            if name not in columns:
                connection.execute(text(f"ALTER TABLE photos ADD COLUMN IF NOT EXISTS {name} {sql_type} NULL"))
        if "rating" not in columns:
            connection.execute(text("ALTER TABLE photos ADD COLUMN IF NOT EXISTS rating INTEGER NOT NULL DEFAULT 0"))
    inspector = inspect(engine)
    if inspector.has_table("albums"):
        album_columns = {column["name"] for column in inspector.get_columns("albums")}
        if "thumbnail_photo_id" not in album_columns:
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE albums ADD COLUMN IF NOT EXISTS thumbnail_photo_id INTEGER NULL"))
    if inspector.has_table("categories"):
        category_columns = {column["name"] for column in inspector.get_columns("categories")}
        if "thumbnail_photo_ids" not in category_columns:
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE categories ADD COLUMN IF NOT EXISTS thumbnail_photo_ids JSON NULL"))
    photo_indexes = {index["name"] for index in inspector.get_indexes("photos")}
    if "ix_photos_album_rating" not in photo_indexes:
        with engine.begin() as connection:
            connection.execute(text("CREATE INDEX ix_photos_album_rating ON photos (album_id, rating)"))
    if inspector.has_table("notifications"):
        notification_columns = {column["name"] for column in inspector.get_columns("notifications")}
        with engine.begin() as connection:
            if "first_photo_id" not in notification_columns:
                connection.execute(text("ALTER TABLE notifications ADD COLUMN IF NOT EXISTS first_photo_id INTEGER NULL"))
            foreign_keys = inspector.get_foreign_keys("notifications")
            if not any("first_photo_id" in key["constrained_columns"] for key in foreign_keys):
                connection.execute(text("ALTER TABLE notifications ADD CONSTRAINT fk_notifications_first_photo FOREIGN KEY (first_photo_id) REFERENCES photos(id) ON DELETE SET NULL"))
    if inspector.has_table("photo_faces"):
        face_columns = {column["name"] for column in inspector.get_columns("photo_faces")}
        with engine.begin() as connection:
            if "embedding" not in face_columns:
                connection.execute(text("ALTER TABLE photo_faces ADD COLUMN IF NOT EXISTS embedding BLOB NULL"))
            if "embedding_version" not in face_columns:
                connection.execute(text("ALTER TABLE photo_faces ADD COLUMN IF NOT EXISTS embedding_version VARCHAR(32) NULL"))
            if "label_locked" not in face_columns:
                connection.execute(text("ALTER TABLE photo_faces ADD COLUMN IF NOT EXISTS label_locked BOOLEAN NOT NULL DEFAULT 0"))
    if inspector.has_table("push_subscriptions"):
        subscription_columns = {column["name"] for column in inspector.get_columns("push_subscriptions")}
        if "locale" not in subscription_columns:
            with engine.begin() as connection:
                connection.execute(text("ALTER TABLE push_subscriptions ADD COLUMN IF NOT EXISTS locale VARCHAR(2) NOT NULL DEFAULT 'en'"))
    if inspector.has_table("users"):
        user_columns = {column["name"] for column in inspector.get_columns("users")}
        user_indexes = {index["name"] for index in inspector.get_indexes("users")}
        with engine.begin() as connection:
            if "activation_token_hash" not in user_columns:
                connection.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS activation_token_hash VARCHAR(64) NULL"))
            if "activation_expires_at" not in user_columns:
                connection.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS activation_expires_at DATETIME NULL"))
            if "ix_users_activation_token_hash" not in user_indexes:
                connection.execute(text("CREATE INDEX ix_users_activation_token_hash ON users (activation_token_hash)"))
