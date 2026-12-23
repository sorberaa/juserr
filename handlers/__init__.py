from aiogram import Router

from .common import router as common_router
from .tap import router as tap_router
from .shops import router as shops_router
from .admin import router as admin_router

main_router = Router()
main_router.include_router(common_router)
main_router.include_router(tap_router)
main_router.include_router(shops_router)
main_router.include_router(admin_router)
