from fastapi import APIRouter

from . import albums, auth, categories, photos, stats, users, notifications, piwigo, faces

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(albums.router)
api_router.include_router(categories.router)
api_router.include_router(photos.router)
api_router.include_router(users.router)
api_router.include_router(stats.router)
api_router.include_router(notifications.router)
api_router.include_router(piwigo.router)
api_router.include_router(faces.router)
