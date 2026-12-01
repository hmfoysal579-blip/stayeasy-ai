"""Seed a test hotel + room + hotel-scoped admin user for Phase 7.4 verification."""
import sys
sys.path.insert(0, '.')
from backend.app.database import SessionLocal
from backend.app.database.models.hotel import Hotel
from backend.app.database.models.room import Room
from backend.app.database.models.user import User
from backend.app.security import hash_password


SEED_HOTEL_CODE = "TEST-HOTEL-1"
SEED_USERNAME = "conf_admin"
SEED_PASSWORD = "testpassword123"
SEED_ROOM_NUMBER = "101"


def main():
    db = SessionLocal()
    try:
        hotel = db.query(Hotel).filter(Hotel.code == SEED_HOTEL_CODE).first()
        if hotel is None:
            hotel = Hotel(
                name="Test Hotel (Phase 7.4)",
                code=SEED_HOTEL_CODE,
                city="Test City",
                country="TC",
                currency="USD",
                is_active=True,
            )
            db.add(hotel); db.commit(); db.refresh(hotel)
            print(f"CREATED hotel: id={hotel.id} code={hotel.code}")
        else:
            print(f"EXISTS  hotel: id={hotel.id} code={hotel.code}")

        room = db.query(Room).filter(
            Room.hotel_id == hotel.id,
            Room.room_number == SEED_ROOM_NUMBER,
        ).first()
        if room is None:
            room = Room(
                hotel_id=hotel.id,
                room_number=SEED_ROOM_NUMBER,
                room_type="standard",
                capacity=2,
                floor=1,
                base_price=100,
                currency="USD",
                status="available",
                is_active=True,
            )
            db.add(room); db.commit(); db.refresh(room)
            print(f"CREATED room:  id={room.id} number={room.room_number} status={room.status}")
        else:
            print(f"EXISTS  room:  id={room.id} number={room.room_number} status={room.status}")

        user = db.query(User).filter(User.username == SEED_USERNAME).first()
        if user is None:
            user = User(
                username=SEED_USERNAME,
                email="conf_admin@test.local",
                hashed_password=hash_password(SEED_PASSWORD),
                full_name="Phase 7.4 Test Admin",
                role="admin",
                hotel_id=hotel.id,
                is_active=True,
            )
            db.add(user); db.commit(); db.refresh(user)
            print(f"CREATED user:  id={user.id} username={user.username} hotel_id={user.hotel_id}")
        else:
            if user.hotel_id != hotel.id:
                user.hotel_id = hotel.id
                db.commit()
                print(f"UPDATED user:  {user.username} -> hotel_id={hotel.id}")
            else:
                print(f"EXISTS  user:  id={user.id} username={user.username} hotel_id={user.hotel_id}")

        print("")
        print("=== SEED COMPLETE ===")
        print(f"  login username: {SEED_USERNAME}")
        print(f"  login password: {SEED_PASSWORD}")
        print(f"  hotel_id:       {hotel.id}")
        print(f"  room number:    {SEED_ROOM_NUMBER}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
