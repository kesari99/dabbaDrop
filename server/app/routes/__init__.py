"""Every API route, gathered in one router. main.py mounts it under /api.

Request flow: routes -> controllers -> services -> models/database.
"""

from fastapi import APIRouter

from app.routes import (
    case_routes,
    chat_routes,
    customer_routes,
    dev_routes,
    health_routes,
    order_routes,
    payment_routes,
    refund_routes,
)

api_router = APIRouter()
api_router.include_router(health_routes.router)
api_router.include_router(chat_routes.router)
api_router.include_router(customer_routes.router)
api_router.include_router(order_routes.router)
api_router.include_router(payment_routes.router)
api_router.include_router(refund_routes.router)
api_router.include_router(case_routes.router)
api_router.include_router(dev_routes.router)  # demo only
