import unittest
from datetime import datetime, timedelta

from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Album, Category, Photo, User
from app.routers.photos import list_photos, update_photo
from app.schemas import PhotoUpdate
from app.security import hash_password
from app.serializers import album_out, build_category_tree, photo_out


class RatingTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite://')
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, expire_on_commit=False)()
        self.album = Album(name='Family', slug='family')
        self.other_album = Album(name='Other', slug='other')
        self.db.add_all([self.album, self.other_album])
        self.db.flush()
        self.admin = User(
            username='admin', display_name='Admin', role='admin',
            is_active=True, password_hash=hash_password('Admin123!'),
        )
        self.editor = User(
            username='editor', display_name='Editor', role='editor',
            album_id=self.album.id, is_active=True,
            password_hash=hash_password('Editor123!'),
        )
        self.db.add_all([self.admin, self.editor])
        self.db.flush()
        self.parent = Category(album_id=self.album.id, name='Travel', sort_order=1)
        self.db.add(self.parent)
        self.db.flush()
        self.child = Category(
            album_id=self.album.id, parent_id=self.parent.id, name='City Lights', sort_order=1
        )
        self.db.add(self.child)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def photo(self, title, rating=0, category=None, created_at=None):
        created_at = created_at or datetime(2026, 1, 1)
        photo = Photo(
            album_id=self.album.id,
            category_id=category.id if category else None,
            storage_key=f'{title}.jpg',
            display_key=f'{title}-display.jpg',
            thumb_key=f'{title}-thumb.jpg',
            original_name=f'{title}.jpg',
            title=title,
            rating=rating,
            created_at=created_at,
            updated_at=created_at,
        )
        self.db.add(photo)
        self.db.flush()
        return photo

    def list(self, **overrides):
        params = dict(
            album_id=self.album.id, category_id=None, include_descendants=True,
            uncategorized=False, q=None, min_rating=0, sort='newest', page=1,
            page_size=48, user=self.admin, db=self.db,
        )
        params.update(overrides)
        return list_photos(**params)

    def test_rating_is_exposed_and_limited_to_zero_through_five(self):
        photo = self.photo('Sunset', rating=4)
        self.assertEqual(photo_out(photo).rating, 4)
        self.assertEqual(PhotoUpdate(rating=5).rating, 5)
        self.assertEqual(PhotoUpdate(rating=0).rating, 0)
        for invalid in (-1, 6):
            with self.subTest(rating=invalid), self.assertRaises(ValidationError):
                PhotoUpdate(rating=invalid)

    def test_editor_can_rate_and_clear_a_photo(self):
        photo = self.photo('Sunset')
        result = update_photo(photo.id, PhotoUpdate(rating=5), self.editor, self.db)
        self.assertEqual(result.rating, 5)
        self.assertEqual(self.db.get(Photo, photo.id).rating, 5)

        result = update_photo(photo.id, PhotoUpdate(rating=0), self.editor, self.db)
        self.assertEqual(result.rating, 0)

        result = update_photo(photo.id, PhotoUpdate(rating=None), self.editor, self.db)
        self.assertEqual(result.rating, 0)

    def test_list_filters_by_minimum_rating_and_sorts_highest_first(self):
        base = datetime(2026, 1, 1)
        low = self.photo('Low', rating=1, created_at=base)
        mid = self.photo('Mid', rating=3, created_at=base + timedelta(days=1))
        high = self.photo('High', rating=5, created_at=base + timedelta(days=2))
        unrated = self.photo('Unrated', rating=0, created_at=base + timedelta(days=3))

        filtered = self.list(min_rating=3, sort='rating')
        self.assertEqual([item.id for item in filtered.items], [high.id, mid.id])
        self.assertEqual(filtered.total, 2)

        everything = self.list(sort='rating')
        self.assertEqual(
            [item.id for item in everything.items],
            [high.id, mid.id, low.id, unrated.id],
        )

        with self.assertRaises(ValidationError):
            PhotoUpdate(rating=9)

    def test_folder_previews_and_album_cover_prefer_higher_ratings(self):
        base = datetime(2026, 1, 1)
        top = self.photo('Top', rating=5, category=self.child, created_at=base)
        newer_low = self.photo(
            'Newer low', rating=1, category=self.child, created_at=base + timedelta(days=2)
        )
        newest_unrated = self.photo(
            'Newest unrated', rating=0, category=self.child, created_at=base + timedelta(days=3)
        )

        def find(nodes, category_id):
            for node in nodes:
                if node.id == category_id:
                    return node
                found = find(node.children, category_id)
                if found:
                    return found
            return None

        tree = build_category_tree(self.db, self.album.id)
        child = find(tree, self.child.id)
        self.assertEqual(
            [preview.id for preview in child.preview_photos],
            [top.id, newer_low.id, newest_unrated.id],
        )

        cover = album_out(self.db, self.album)
        self.assertEqual(cover.cover_photo_id, top.id)


if __name__ == '__main__':
    unittest.main()
