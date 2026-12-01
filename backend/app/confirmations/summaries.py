"""Phase 7.4 — Server-built human-readable summaries for confirmations."""
from typing import Any, Dict
from pydantic import BaseModel


def build_summary(tool_name: str, args: BaseModel) -> Dict[str, Any]:
    try:
        d = args.model_dump()
    except Exception:
        return {"title": f"Action: {tool_name}", "changes": []}

    def _short(s, n=200):
        if s is None:
            return None
        s = str(s)
        return s if len(s) <= n else s[:n] + "..."

    if tool_name == "room_status_update":
        return {
            "title": f"Update room {d.get('room_number')} status",
            "changes": [{"field": "status", "value": d.get("status")}],
        }
    if tool_name == "housekeeping_task_create":
        changes = [{"field": "room", "value": d.get("room_number")}]
        for f in ("status", "priority"):
            if d.get(f):
                changes.append({"field": f, "value": d[f]})
        if d.get("notes"):
            changes.append({"field": "notes", "value": _short(d["notes"])})
        return {"title": f"Create housekeeping task for room {d.get('room_number')}", "changes": changes}
    if tool_name == "housekeeping_task_update":
        changes = [{"field": "task_id", "value": d.get("task_id")}]
        for f in ("status", "priority", "assigned_user_id"):
            if d.get(f) is not None:
                changes.append({"field": f, "value": d[f]})
        if d.get("notes") is not None:
            changes.append({"field": "notes", "value": _short(d["notes"])})
        return {"title": f"Update housekeeping task #{d.get('task_id')}", "changes": changes}
    if tool_name == "maintenance_request_create":
        changes = [{"field": "room", "value": d.get("room_number")}]
        for f in ("priority",):
            if d.get(f):
                changes.append({"field": f, "value": d[f]})
        if d.get("notes"):
            changes.append({"field": "notes", "value": _short(d["notes"])})
        return {"title": f"Create maintenance request for room {d.get('room_number')}", "changes": changes}
    if tool_name == "maintenance_request_update":
        changes = [{"field": "task_id", "value": d.get("task_id")}]
        for f in ("status", "priority", "assigned_user_id"):
            if d.get(f) is not None:
                changes.append({"field": f, "value": d[f]})
        if d.get("notes") is not None:
            changes.append({"field": "notes", "value": _short(d["notes"])})
        return {"title": f"Update maintenance request #{d.get('task_id')}", "changes": changes}
    return {"title": f"Action: {tool_name}", "changes": []}
