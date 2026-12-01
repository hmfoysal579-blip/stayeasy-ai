"""Phase 9.1 — Management Dashboard API."""
from datetime import date, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.app.database import get_db
from backend.app.database.models.room import Room
from backend.app.database.models.reservation import Reservation
from backend.app.database.models.housekeeping_task import HousekeepingTask
from backend.app.database.models.maintenance_task import MaintenanceTask
from backend.app.database.models.restaurant import Order
from backend.app.database.models.guest_experience import GuestComplaint, GuestFeedback
from backend.app.database.models.user import User
from backend.app.database.schemas.management import ManagementDashboardResponse
from backend.app.security.permission_dependencies import require_permission

router = APIRouter(tags=["management"])


@router.get("/dashboard", response_model=ManagementDashboardResponse)
async def get_management_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("report.view")),
):
    """Calculate real-time management KPIs and alerts."""
    hotel_id = current_user.hotel_id
    today = date.today()
    next_week = today + timedelta(days=7)

    # 1. Room Metrics
    total_rooms = db.query(func.count(Room.id)).filter(Room.hotel_id == hotel_id, Room.is_active == True).scalar() or 1
    occupied_rooms = db.query(func.count(Room.id)).filter(Room.hotel_id == hotel_id, Room.status == "occupied").scalar() or 0
    available_rooms = db.query(func.count(Room.id)).filter(Room.hotel_id == hotel_id, Room.status == "available").scalar() or 0
    maintenance_rooms = db.query(func.count(Room.id)).filter(
        Room.hotel_id == hotel_id,
        Room.status.in_(("maintenance", "out_of_service"))
    ).scalar() or 0

    occupancy_rate = round((occupied_rooms / total_rooms) * 100, 1) if total_rooms > 0 else 0.0

    # 2. Reservation Metrics
    todays_arrivals = db.query(func.count(Reservation.id)).filter(
        Reservation.hotel_id == hotel_id,
        Reservation.arrival_date == today,
        Reservation.status == "confirmed"
    ).scalar() or 0

    todays_departures = db.query(func.count(Reservation.id)).filter(
        Reservation.hotel_id == hotel_id,
        Reservation.departure_date == today,
        Reservation.status == "confirmed"
    ).scalar() or 0

    upcoming_arrivals_7_days = db.query(func.count(Reservation.id)).filter(
        Reservation.hotel_id == hotel_id,
        Reservation.arrival_date > today,
        Reservation.arrival_date <= next_week,
        Reservation.status == "confirmed"
    ).scalar() or 0

    # 3. Department Metrics
    pending_hk = db.query(func.count(HousekeepingTask.id)).filter(HousekeepingTask.hotel_id == hotel_id, HousekeepingTask.status == "pending").scalar() or 0
    active_maint = db.query(func.count(MaintenanceTask.id)).filter(MaintenanceTask.hotel_id == hotel_id, MaintenanceTask.status.in_(("pending", "in_progress"))).scalar() or 0
    active_orders = db.query(func.count(Order.id)).filter(Order.hotel_id == hotel_id, Order.status.in_(("new", "confirmed", "preparing"))).scalar() or 0
    open_complaints = db.query(func.count(GuestComplaint.id)).filter(GuestComplaint.hotel_id == hotel_id, GuestComplaint.status != "closed").scalar() or 0

    # 4. Guest Satisfaction
    avg_rating = db.query(func.avg(GuestFeedback.rating)).filter(GuestFeedback.hotel_id == hotel_id).scalar()
    guest_satisfaction = round(float(avg_rating), 1) if avg_rating else 0.0

    # 5. Room Status Breakdown
    room_status_breakdown = [
        {"name": "Occupied", "value": occupied_rooms, "color": "#0ea5e9"},
        {"name": "Available", "value": available_rooms, "color": "#22c55e"},
        {"name": "Maintenance", "value": maintenance_rooms, "color": "#f59e0b"}
    ]

    # 6. Reservation Status Distribution
    res_counts = db.query(Reservation.status, func.count(Reservation.id)).filter(
        Reservation.hotel_id == hotel_id
    ).group_by(Reservation.status).all()
    reservation_status_distribution = {status: count for status, count in res_counts}

    # 7. Alerts
    alerts = []

    urgent_maint = db.query(MaintenanceTask).filter(
        MaintenanceTask.hotel_id == hotel_id,
        MaintenanceTask.priority == "urgent",
        MaintenanceTask.status != "completed"
    ).first()
    if urgent_maint:
        alerts.append({
            "type": "Maintenance",
            "message": f"Urgent repair needed: {urgent_maint.notes or 'Check task #' + str(urgent_maint.id)}",
            "severity": "high"
        })

    high_comp = db.query(GuestComplaint).filter(
        GuestComplaint.hotel_id == hotel_id,
        GuestComplaint.severity == "high",
        GuestComplaint.status != "closed"
    ).first()
    if high_comp:
        alerts.append({
            "type": "Complaint",
            "message": f"High priority guest issue: {high_comp.description[:40]}...",
            "severity": "high"
        })

    if pending_hk > 5:
        alerts.append({
            "type": "Housekeeping",
            "message": f"{pending_hk} rooms are waiting to be cleaned.",
            "severity": "medium"
        })

    if not alerts:
        alerts.append({
            "type": "System",
            "message": "All departments operating normally.",
            "severity": "low"
        })

    return {
        "occupancy_rate": occupancy_rate,
        "guest_satisfaction": guest_satisfaction,
        "available_rooms": available_rooms,
        "occupied_rooms": occupied_rooms,
        "maintenance_rooms": maintenance_rooms,
        "todays_arrivals": todays_arrivals,
        "todays_departures": todays_departures,
        "upcoming_arrivals_7_days": upcoming_arrivals_7_days,
        "pending_housekeeping": pending_hk,
        "active_maintenance": active_maint,
        "active_restaurant_orders": active_orders,
        "open_complaints": open_complaints,
        "room_status_breakdown": room_status_breakdown,
        "reservation_status_distribution": reservation_status_distribution,
        "alerts": alerts
    }
