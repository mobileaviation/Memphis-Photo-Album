import unittest

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Album, Category, Photo, User
from app.routers.categories import update_category
from app.schemas import CategoryUpdate
from app.serializers import build_category_tree


class CategoryThumbnailTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite://')
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, expire_on_commit=False)()
        self.album = Album(name='Family', slug='family')
        self.other = Album(name='Other', slug='other')
        self.db.add_all([self.album, self.other])
        self.db.flush()
        self.parent = Category(album_id=self.album.id, name='Trips')
        self.sibling = Category(album_id=self.album.id, name='Other trips')
        self.db.add_all([self.parent, self.sibling])
        self.db.flush()
        self.child = Category(album_id=self.album.id, parent_id=self.parent.id, name='Beach')
        self.db.add(self.child)
        self.admin = self.user('admin', 'admin')
        self.member = self.user('member', 'editor', self.album.id)
        self.viewer = self.user('viewer', 'viewer', self.album.id)
        self.outsider = self.user('outsider', 'editor', self.other.id)
        self.db.flush()
        self.first = self.photo(self.parent, 'First', rating=1)
        self.second = self.photo(self.child, 'Second', rating=2)
        self.top = self.photo(self.parent, 'Top', rating=5)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def user(self, username, role, album_id=None):
        user = User(username=username, display_name=username, role=role, album_id=album_id,
                    password_hash='unused', is_active=True)
        self.db.add(user)
        return user

    def photo(self, category, name, rating=0, album=None):
        photo = Photo(album_id=(album or self.album).id, category_id=category.id if category else None,
                      storage_key=f'{name}.jpg', display_key=f'{name}.jpg', thumb_key=f'{name}.jpg',
                      original_name=f'{name}.jpg', rating=rating)
        self.db.add(photo)
        self.db.flush()
        return photo

    def node(self, category=None):
        category = category or self.parent
        def find(nodes):
            for node in nodes:
                if node.id == category.id:
                    return node
                child = find(node.children)
                if child:
                    return child
        return find(build_category_tree(self.db, self.album.id))

    def update(self, ids, user=None):
        return update_category(self.parent.id, CategoryUpdate(thumbnail_photo_ids=ids),
                               user or self.member, self.db)

    def test_member_selects_ordered_photos_from_category_and_descendants(self):
        ids = [self.second.id, self.first.id]
        result = self.update(ids)
        self.assertEqual(result['thumbnail_photo_ids'], ids)
        self.db.expire_all()
        self.assertEqual(self.db.get(Category, self.parent.id).thumbnail_photo_ids, ids)
        node = self.node()
        self.assertEqual(node.thumbnail_photo_ids, ids)
        self.assertEqual([photo.id for photo in node.preview_photos], ids)
        self.assertTrue(all(photo.version for photo in node.preview_photos))
        self.assertEqual(node.total_photos, 3)

    def test_admin_can_select_one_thumbnail_and_unrelated_edits_preserve_it(self):
        self.update([self.first.id], self.admin)
        update_category(self.parent.id, CategoryUpdate(description='Updated'), self.member, self.db)
        self.assertEqual([photo.id for photo in self.node().preview_photos], [self.first.id])

    def test_reset_restores_automatic_selection(self):
        for reset in ([], None):
            self.update([self.first.id])
            self.update(reset)
            node = self.node()
            self.assertEqual(node.thumbnail_photo_ids, [])
            self.assertEqual(node.preview_photos[0].id, self.top.id)

    def test_invalid_selection_rejected_without_changing_category(self):
        sibling_photo = self.photo(self.sibling, 'Sibling')
        unfiled = self.photo(None, 'Unfiled')
        foreign = self.photo(None, 'Foreign', album=self.other)
        self.db.commit()
        self.update([self.first.id])
        for photo_id in (sibling_photo.id, unfiled.id, foreign.id, 99999):
            with self.subTest(photo_id=photo_id), self.assertRaises(HTTPException) as error:
                self.update([photo_id])
            self.assertEqual(error.exception.status_code, 400)
            self.assertEqual(self.parent.thumbnail_photo_ids, [self.first.id])

    def test_viewers_and_other_album_members_cannot_change_thumbnails(self):
        for user in (self.viewer, self.outsider):
            with self.subTest(role=user.role), self.assertRaises(HTTPException) as error:
                self.update([self.first.id], user)
            self.assertEqual(error.exception.status_code, 403)

    def test_selection_has_at_most_three_distinct_positive_ids(self):
        for ids in ([1, 2, 3, 4], [1, 1], [0], [-1]):
            with self.subTest(ids=ids), self.assertRaises(ValidationError):
                CategoryUpdate(thumbnail_photo_ids=ids)
        self.update([self.first.id, self.second.id, self.top.id])
        self.assertEqual(len(self.node().preview_photos), 3)

    def test_deleted_and_moved_photos_fall_back_without_broken_thumbnails(self):
        self.update([self.first.id, self.second.id])
        self.db.delete(self.first)
        self.db.commit()
        self.assertEqual([photo.id for photo in self.node().preview_photos], [self.second.id])
        self.second.category_id = self.sibling.id
        self.db.commit()
        self.assertEqual(self.node().thumbnail_photo_ids, [])
        self.assertEqual([photo.id for photo in self.node().preview_photos], [self.top.id])

    def test_moving_a_subcategory_invalidates_parent_selection(self):
        self.update([self.second.id])
        update_category(self.child.id, CategoryUpdate(parent_id=self.sibling.id), self.member, self.db)
        self.assertEqual(self.node().thumbnail_photo_ids, [])
        self.assertEqual(self.node().preview_photos[0].id, self.top.id)

    def test_empty_parent_inherits_manual_child_previews(self):
        self.first.category_id = self.child.id
        self.top.category_id = self.child.id
        self.db.commit()
        update_category(self.child.id, CategoryUpdate(thumbnail_photo_ids=[self.first.id]), self.member, self.db)
        self.assertEqual([photo.id for photo in self.node().preview_photos], [self.first.id])


if __name__ == '__main__':
    unittest.main()
