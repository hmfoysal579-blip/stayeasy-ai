"""Phase 7.4 — Create a real test confirmation.
Usage:
  python scripts/test_create_confirmation.py            # auto-pick admin user with a room
  python scripts/test_create_confirmation.py <username> # explicit
"""
import sys
sys.path.insert(0, '.')

# Register all tools BEFORE using the confirmation service
from backend.app.tools.definitions import (
    register_read_tools, register_action_tools,
)
register_read_tools()
register_action_tools()

from backend.app.database import SessionLocal
from backend.app.database.models.user import User
from backend.app.database.models.room import Room
from backend.app.confirmations.service import create_confirmation


def main():
    db = SessionLocal()
    try:
        if len(sys.argv) >= 2:
            username = sys.argv[1]
            user = db.query(User).filter(User.username == username).first()
            if user is None:
                print(f"User not found: {username}")
                sys.exit(1)
        else:
            candidates = db.query(User).filter(
                User.hotel_id != None,
                User.is_active == True,
                User.role.in_(["admin", "manager"]),
            ).all()
            user = None
            for c in candidates:
                room = db.query(Room).filter(
                    Room.hotel_id == c.hotel_id,
                    Room.is_active == True,
                ).first()
                if room is not None:
                    user = c
                    break
            if user is None:
                print("No admin/manager user with a hotel and active room found.")
                sys.exit(1)

        if user.hotel_id is None:
            print(f"User {user.username} is global — cannot create confirmation.")
            sys.exit(1)

        room = db.query(Room).filter(
            Room.hotel_id == user.hotel_id,
            Room.is_active == True,
        ).first()
        if room is None:
            print(f"No active rooms in hotel {user.hotel_id}.")
            sys.exit(1)

        conf = create_confirmation(
            db, user, "room_status_update",
            {"room_number": room.room_number, "status": "maintenance"},
        )
        print(f"Created confirmation #{conf.id}")
        print(f"  user:     {user.username} (id={user.id}, role={user.role}, hotel_id={user.hotel_id})")
        print(f"  room:     {room.room_number} (hotel_id={room.hotel_id})")
        print(f"  tool:     {conf.tool_name}")
        print(f"  expires:  {conf.expires_at}")
        print("")
        print("Login as '" + user.username + "' at the preview URL, then go to:")
        print("  <preview-url>/?page=confirmations")
    finally:
        db.close()


if __name__ == "__main__":
    main()
