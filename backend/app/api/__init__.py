"""API endpoints package."""

from fastapi import APIRouter
from backend.app.api.auth import router as auth_router
from backend.app.api.hotels import router as hotels_router
from backend.app.api.rooms import router as rooms_router
from backend.app.api.users import router as users_router
from backend.app.api.guests import router as guests_router
from backend.app.api.reservations import router as reservations_router
from backend.app.api.housekeeping import router as housekeeping_router
from backend.app.api.maintenance import router as maintenance_router
from backend.app.api.complaints import router as complaints_router
from backend.app.api.restaurant import router as restaurant_router
from backend.app.api.notifications import router as notifications_router
from backend.app.api.room_service import router as room_service_router
from backend.app.api.chat import router as chat_router
from backend.app.api.memory import router as memory_router
from backend.app.api.documents import router as documents_router
from backend.app.api.conversations import router as conversations_router
from backend.app.api.confirmations import router as confirmations_router
from backend.app.api.audit import router as audit_router
from backend.app.api.reception import router as reception_router
from backend.app.api.analytics import router as analytics_router
from backend.app.api.guest_requests import router as guest_requests_router
from backend.app.api.restaurant_orders import router as restaurant_orders_router
from backend.app.api.guest_experience import router as guest_experience_router
from backend.app.api.management import router as management_router
from backend.app.api.analytics_trends import router as analytics_trends_router

api_router = APIRouter(prefix="/api", tags=["API"])

api_router.include_router(auth_router)
api_router.include_router(hotels_router, prefix="/hotels", tags=["hotels"])
api_router.include_router(rooms_router, prefix="/rooms", tags=["rooms"])
api_router.include_router(users_router)
api_router.include_router(guests_router, prefix="/guests", tags=["guests"])
api_router.include_router(reservations_router, prefix="/reservations", tags=["reservations"])
api_router.include_router(housekeeping_router, prefix="/housekeeping", tags=["housekeeping"])
api_router.include_router(maintenance_router, prefix="/maintenance", tags=["maintenance"])
api_router.include_router(complaints_router, prefix="/complaints", tags=["complaints"])
api_router.include_router(restaurant_router, prefix="/restaurant", tags=["restaurant"])
api_router.include_router(notifications_router, prefix="/notifications", tags=["notifications"])
api_router.include_router(room_service_router, prefix="/room-service", tags=["room-service"])
api_router.include_router(chat_router, prefix="/chat", tags=["chat"])
api_router.include_router(memory_router, prefix="/memory", tags=["memory"])
api_router.include_router(documents_router, prefix="/documents", tags=["documents"])
api_router.include_router(conversations_router, prefix="/conversations", tags=["conversations"])
api_router.include_router(confirmations_router, prefix="/confirmations", tags=["confirmations"])
api_router.include_router(audit_router, prefix="/audit", tags=["audit"])
api_router.include_router(reception_router, prefix="/reception", tags=["reception"])
api_router.include_router(analytics_router, prefix="/analytics", tags=["analytics"])
api_router.include_router(guest_requests_router, prefix="/guest-requests", tags=["guest-requests"])
api_router.include_router(restaurant_orders_router, prefix="/restaurant/orders", tags=["restaurant-orders"])
api_router.include_router(guest_experience_router, prefix="/guest-experience", tags=["guest-experience"])
api_router.include_router(management_router, prefix="/management", tags=["management"])
api_router.include_router(analytics_trends_router, prefix="/analytics", tags=["analytics"])

__all__ = ["api_router"]
