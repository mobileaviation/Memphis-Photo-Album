import unittest

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Album, Category, Photo, User
from app.routers import albums as routes
from app.schemas import AlbumCoverUpdate, AlbumUpdate
from app.serializers import album_out


class AlbumThumbnailTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite://')
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, expire_on_commit=False)()
        self.album = Album(name='Family', slug='family')
        self.other = Album(name='Other', slug='other')
        self.db.add_all([self.album, self.other])
        self.db.flush()
        self.category = Category(album_id=self.album.id, name='Trips')
        self.db.add(self.category)
        self.db.flush()
        self.admin = self.user('admin', 'admin')
        self.member = self.user('member', 'editor', self.album.id)
        self.viewer = self.user('viewer', 'viewer', self.album.id)
        self.outsider = self.user('outsider', 'editor', self.other.id)
        self.chosen = self.photo('Chosen', category_id=self.category.id)
        self.top = self.photo('Top', rating=5)
        self.foreign = self.photo('Foreign', album=self.other)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def user(self, username, role, album_id=None):
        user = User(username=username, display_name=username, role=role, album_id=album_id,
                    password_hash='unused', is_active=True)
        self.db.add(user)
        return user

    def photo(self, name, category_id=None, rating=0, album=None):
        photo = Photo(album_id=(album or self.album).id, category_id=category_id,
                      storage_key=f'{name}.jpg', display_key=f'{name}.jpg', thumb_key=f'{name}.jpg',
                      original_name=f'{name}.jpg', rating=rating)
        self.db.add(photo)
        self.db.flush()
        return photo

    def update(self, photo_id, user=None):
        return routes.update_album_cover(self.album.id, AlbumCoverUpdate(thumbnail_photo_id=photo_id),
                                         user or self.member, self.db)

    def test_member_selects_cover_and_all_readers_receive_it(self):
        result = self.update(self.chosen.id)
        self.assertEqual(result.cover_photo_id, self.chosen.id)
        self.assertEqual(result.thumbnail_photo_id, self.chosen.id)
        self.assertTrue(result.cover_version)
        self.db.expire_all()
        self.assertEqual(self.db.get(Album, self.album.id).thumbnail_photo_id, self.chosen.id)
        self.assertEqual(routes.get_album(self.album.id, self.viewer, self.db).cover_photo_id, self.chosen.id)
        self.assertEqual(routes.list_albums(self.viewer, self.db)[0].cover_photo_id, self.chosen.id)

    def test_admin_can_choose_uncategorized_photo_and_reset_to_automatic(self):
        self.update(self.chosen.id, self.admin)
        self.update(self.top.id, self.admin)
        self.assertEqual(album_out(self.db, self.album).thumbnail_photo_id, self.top.id)
        result = self.update(None, self.admin)
        self.assertIsNone(result.thumbnail_photo_id)
        self.assertEqual(result.cover_photo_id, self.top.id)

    def test_admin_edit_saves_thumbnail_and_omitted_field_preserves_selection(self):
        result = routes.update_album(self.album.id, AlbumUpdate(thumbnail_photo_id=self.chosen.id), self.admin, self.db)
        self.assertEqual(result.thumbnail_photo_id, self.chosen.id)
        result = routes.update_album(self.album.id, AlbumUpdate(description='Updated'), self.admin, self.db)
        self.assertEqual(result.thumbnail_photo_id, self.chosen.id)
        result = routes.update_album(self.album.id, AlbumUpdate(thumbnail_photo_id=None), self.admin, self.db)
        self.assertIsNone(result.thumbnail_photo_id)

    def test_viewers_and_foreign_members_cannot_change_cover(self):
        for user in (self.viewer, self.outsider):
            with self.subTest(role=user.role), self.assertRaises(HTTPException) as error:
                self.update(self.chosen.id, user)
            self.assertEqual(error.exception.status_code, 403)

    def test_foreign_and_missing_photos_are_rejected(self):
        self.update(self.chosen.id)
        for photo_id in (self.foreign.id, 99999):
            with self.subTest(photo_id=photo_id), self.assertRaises(HTTPException) as error:
                self.update(photo_id)
            self.assertEqual(error.exception.status_code, 400)
            self.assertEqual(self.album.thumbnail_photo_id, self.chosen.id)

    def test_deleted_or_moved_photo_falls_back_to_rated_cover(self):
        self.update(self.chosen.id)
        self.chosen.album_id = self.other.id
        self.db.commit()
        result = album_out(self.db, self.album)
        self.assertIsNone(result.thumbnail_photo_id)
        self.assertEqual(result.cover_photo_id, self.top.id)
        self.chosen.album_id = self.album.id
        self.db.commit()
        self.db.delete(self.chosen)
        self.db.commit()
        result = album_out(self.db, self.album)
        self.assertIsNone(result.thumbnail_photo_id)
        self.assertEqual(result.cover_photo_id, self.top.id)

    def test_empty_album_has_no_cover(self):
        empty = Album(name='Empty', slug='empty')
        self.db.add(empty)
        self.db.flush()
        self.assertIsNone(album_out(self.db, empty).cover_photo_id)

    def test_positive_photo_ids_and_explicit_reset_required(self):
        for value in (0, -1):
            with self.assertRaises(ValidationError):
                AlbumCoverUpdate(thumbnail_photo_id=value)
        with self.assertRaises(ValidationError):
            AlbumCoverUpdate()

    def test_cover_permission_does_not_grant_album_management(self):
        for route in routes.router.routes:
            if route.path == '/albums/{album_id}' and 'PATCH' in route.methods:
                self.assertTrue(any(dep.call is routes.require_admin for dep in route.dependant.dependencies))
            if route.path == '/albums/{album_id}/cover':
                self.assertTrue(any(dep.call is routes.require_editor for dep in route.dependant.dependencies))


if __name__ == '__main__':
    unittest.main()
