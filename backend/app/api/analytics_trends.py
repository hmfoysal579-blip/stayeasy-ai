"""Phase 9.2 — Analytics Trends API."""
from datetime import date, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.database.models.reservation import Reservation
from backend.app.database.models.room import Room
from backend.app.database.models.housekeeping_task import HousekeepingTask
from backend.app.database.models.maintenance_task import MaintenanceTask
from backend.app.database.models.restaurant import Order
from backend.app.database.models.guest_request import GuestRequest
from backend.app.database.models.guest_experience import GuestComplaint, GuestFeedback
from backend.app.database.models.user import User
from backend.app.database.schemas.analytics import AnalyticsTrendsResponse
from backend.app.security.permission_dependencies import require_permission

router = APIRouter(tags=["analytics"])

MAX_DAYS = 90

@router.get("/trends", response_model=AnalyticsTrendsResponse)
async def get_analytics_trends(
    start_date: date = Query(..., description="Start date (inclusive)"),
    end_date: date = Query(..., description="End date (inclusive)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("report.view")),
):
    """Return daily historical trends for all departments."""
    hotel_id = current_user.hotel_id
    if end_date < start_date:
        raise HTTPException(status_code=400, detail="end_date must be >= start_date")
    
    days = (end_date - start_date).days + 1
    if days > MAX_DAYS:
        raise HTTPException(status_code=400, detail=f"Maximum range is {MAX_DAYS} days")

    # 1. Fetch data
    total_rooms = db.query(Room).filter(
        Room.hotel_id == hotel_id, Room.is_active == True
    ).count() or 1

    reservations = db.query(Reservation).filter(
        Reservation.hotel_id == hotel_id,
        Reservation.arrival_date <= end_date,
        Reservation.departure_date >= start_date,
    ).all()

    hk_tasks = db.query(HousekeepingTask).filter(
        HousekeepingTask.hotel_id == hotel_id,
        HousekeepingTask.created_at >= start_date,
        HousekeepingTask.created_at <= end_date + timedelta(days=1),
    ).all()

    maint_tasks = db.query(MaintenanceTask).filter(
        MaintenanceTask.hotel_id == hotel_id,
        MaintenanceTask.created_at >= start_date,
        MaintenanceTask.created_at <= end_date + timedelta(days=1),
    ).all()

    orders = db.query(Order).filter(
        Order.hotel_id == hotel_id,
        Order.created_at >= start_date,
        Order.created_at <= end_date + timedelta(days=1),
    ).all()

    reqs = db.query(GuestRequest).filter(
        GuestRequest.hotel_id == hotel_id,
        GuestRequest.created_at >= start_date,
        GuestRequest.created_at <= end_date + timedelta(days=1),
    ).all()

    comps = db.query(GuestComplaint).filter(
        GuestComplaint.hotel_id == hotel_id,
        GuestComplaint.created_at >= start_date,
        GuestComplaint.created_at <= end_date + timedelta(days=1),
    ).all()

    fb = db.query(GuestFeedback).filter(
        GuestFeedback.hotel_id == hotel_id,
        GuestFeedback.created_at >= start_date,
        GuestFeedback.created_at <= end_date + timedelta(days=1),
    ).all()

    # 2. Build daily arrays
    occupancy = []
    reservations_daily = []
    housekeeping = []
    maintenance = []
    restaurant = []
    guest_exp = []

    current = start_date
    while current <= end_date:
        d_str = current.isoformat()
        d_next = current + timedelta(days=1)

        # Occupancy: count reservations active on this date (not cancelled)
        active_res = sum(
            1 for r in reservations
            if r.status != "cancelled"
            and r.arrival_date <= current < r.departure_date
        )
        occupancy.append({
            "date": d_str,
            "occupied": active_res,
            "total_rooms": total_rooms,
            "occupancy_rate": round((active_res / total_rooms) * 100, 1) if total_rooms else 0.0
        })

        # Reservations created/checked_in/checked_out on this date
        created = sum(1 for r in reservations if r.created_at.date() == current)
        checked_in = sum(1 for r in reservations if r.checked_in_at and r.checked_in_at.date() == current)
        checked_out = sum(1 for r in reservations if r.checked_out_at and r.checked_out_at.date() == current)
        cancelled = sum(1 for r in reservations if r.status == "cancelled" and r.updated_at.date() == current)
        reservations_daily.append({
            "date": d_str, "created": created, "checked_in": checked_in,
            "checked_out": checked_out, "cancelled": cancelled
        })

        # Housekeeping
        hk_created = sum(1 for t in hk_tasks if t.created_at.date() == current)
        hk_completed = sum(1 for t in hk_tasks if t.status == "completed" and t.updated_at.date() == current)
        housekeeping.append({"date": d_str, "created": hk_created, "completed": hk_completed})

        # Maintenance
        mt_created = sum(1 for t in maint_tasks if t.created_at.date() == current)
        mt_completed = sum(1 for t in maint_tasks if t.status == "completed" and t.updated_at.date() == current)
        maintenance.append({"date": d_str, "created": mt_created, "completed": mt_completed})

        # Restaurant
        ord_created = sum(1 for o in orders if o.created_at.date() == current)
        ord_delivered = sum(1 for o in orders if o.status == "delivered" and o.updated_at.date() == current)
        restaurant.append({"date": d_str, "created": ord_created, "completed": ord_delivered})

        # Guest Experience
        gr = sum(1 for r in reqs if r.created_at.date() == current)
        gc = sum(1 for c in comps if c.created_at.date() == current)
        gf_list = [f for f in fb if f.created_at.date() == current]
        gf = len(gf_list)
        avg = round(sum(f.rating for f in gf_list) / gf, 1) if gf > 0 else 0.0
        guest_exp.append({
            "date": d_str, "requests": gr, "complaints": gc,
            "feedback": gf, "avg_rating": avg
        })

        current = d_next

    return {
        "period_start": start_date.isoformat(),
        "period_end": end_date.isoformat(),
        "days": days,
        "total_rooms": total_rooms,
        "occupancy": occupancy,
        "reservations": reservations_daily,
        "housekeeping": housekeeping,
        "maintenance": maintenance,
        "restaurant": restaurant,
        "guest_experience": guest_exp
    }
