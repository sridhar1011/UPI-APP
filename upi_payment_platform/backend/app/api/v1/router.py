from fastapi import APIRouter
from .admin import router as admin_router
from .auth import router as auth_router
from .payments import router as payments_router
from .users import router as users_router
from .webhooks import router as webhooks_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(auth_router)
api_v1_router.include_router(users_router)
api_v1_router.include_router(payments_router)
api_v1_router.include_router(webhooks_router)
api_v1_router.include_router(admin_router)
