"""Phase 9 — Analytics API endpoints (Manager Dashboard)."""
from fastapi import APIRouter, Depends
from backend.app.database.models.user import User
from backend.app.security.permission_dependencies import require_permission

router = APIRouter(tags=["analytics"])

@router.get("/dashboard")
async def get_manager_dashboard(
    current_user: User = Depends(require_permission("room.view")),
):
    """
    Returns manager KPIs and chart data.
    Note: Currently returns structured mock data to match the UI design.
    In a production environment, this would aggregate actual DB records.
    """
    return {
        "kpis": {
            "occupancy": "84%",
            "occupancy_change": "+2%",
            "revpar": "$145",
            "satisfaction": "4.6/5"
        },
        "revenue_trend": [
            {"week": "Week 1", "revenue": 3200},
            {"week": "Week 2", "revenue": 4100},
            {"week": "Week 3", "revenue": 3800},
            {"week": "Week 4", "revenue": 5200},
            {"week": "Week 5", "revenue": 4900},
            {"week": "Week 6", "revenue": 6800},
        ],
        "room_status": [
            {"name": "Occupied", "value": 84, "color": "#0ea5e9"},
            {"name": "Vacant", "value": 16, "color": "#22c55e"},
            {"name": "Maintenance", "value": 3, "color": "#f59e0b"}
        ],
        "alerts": [
            {"type": "Maintenance", "message": "AC unit in Room 301", "severity": "high"},
            {"type": "Housekeeping", "message": "Corridor inspection needed", "severity": "medium"},
            {"type": "Maintenance", "message": "Please check boiler room", "severity": "high"}
        ]
    }
