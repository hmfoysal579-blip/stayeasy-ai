"""Hotel API tests"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from fastapi import status
from backend.app.database.models.hotel import Hotel
from .conftest import client


class TestHotelCreate:
    """Test hotel creation"""

    def test_create_hotel_as_admin(self, headers_admin, db_session):
        """Test creating hotel as admin"""
        response = client.post(
            "/api/hotels",
            json={
                "name": "Test Hotel",
                "code": "TEST001",
                "description": "Test hotel description",
                "city": "Test City",
                "country": "Test Country",
            },
            headers=headers_admin
        )

        assert response.status_code == status.HTTP_201_CREATED
        data = response.json()
        assert data["name"] == "Test Hotel"
        assert data["code"] == "TEST001"
        assert data["is_active"] is True

    def test_create_hotel_as_manager(self, headers_manager, db_session):
        """Test creating hotel as manager"""
        response = client.post(
            "/api/hotels",
            json={
                "name": "Manager Hotel",
                "code": "MANAGER001",
            },
            headers=headers_manager
        )

        assert response.status_code == status.HTTP_201_CREATED

    def test_create_hotel_as_reception_fails(self, headers_reception):
        """Test that reception cannot create hotels"""
        response = client.post(
            "/api/hotels",
            json={
                "name": "Unauthorized Hotel",
                "code": "UNAUTH001",
            },
            headers=headers_reception
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_create_hotel_without_auth_fails(self):
        """Test that unauthenticated users cannot create hotels"""
        response = client.post(
            "/api/hotels",
            json={
                "name": "Unauthorized Hotel",
                "code": "UNAUTH002",
            }
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_duplicate_hotel_code_fails(self, headers_admin):
        """Test that duplicate hotel codes are rejected"""
        # Create first hotel
        client.post(
            "/api/hotels",
            json={
                "name": "Hotel 1",
                "code": "DUP001",
            },
            headers=headers_admin
        )

        # Try to create duplicate
        response = client.post(
            "/api/hotels",
            json={
                "name": "Hotel 2",
                "code": "DUP001",
            },
            headers=headers_admin
        )

        assert response.status_code == status.HTTP_409_CONFLICT

    def test_invalid_hotel_data_fails(self, headers_admin):
        """Test that invalid data is rejected"""
        response = client.post(
            "/api/hotels",
            json={
                "name": "",  # Empty name not allowed
                "code": "INVALID001",
            },
            headers=headers_admin
        )

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


class TestHotelList:
    """Test hotel listing"""

    def test_list_hotels_as_admin(self, headers_admin):
        """Test listing hotels as admin"""
        # Create some hotels first
        client.post(
            "/api/hotels",
            json={
                "name": "Hotel A",
                "code": "HOTELA",
            },
            headers=headers_admin
        )

        response = client.get(
            "/api/hotels",
            headers=headers_admin
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1

    def test_list_hotels_as_manager(self, headers_manager):
        """Test listing hotels as manager"""
        response = client.get(
            "/api/hotels",
            headers=headers_manager
        )

        assert response.status_code == status.HTTP_200_OK

    def test_list_hotels_as_reception(self, headers_reception):
        """Test listing hotels as reception"""
        response = client.get(
            "/api/hotels",
            headers=headers_reception
        )

        assert response.status_code == status.HTTP_200_OK

    def test_list_hotels_without_auth_fails(self):
        """Test that unauthenticated users cannot list hotels"""
        response = client.get("/api/hotels")

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_list_hotels_as_housekeeping_fails(self, headers_housekeeping):
        """Test that housekeeping cannot list hotels"""
        response = client.get(
            "/api/hotels",
            headers=headers_housekeeping
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN


class TestHotelDetail:
    """Test getting hotel details"""

    def test_get_hotel_as_admin(self, headers_admin):
        """Test getting hotel details as admin"""
        # Create a hotel
        create_response = client.post(
            "/api/hotels",
            json={
                "name": "Detail Test Hotel",
                "code": "DETAIL001",
            },
            headers=headers_admin
        )
        hotel_id = create_response.json()["id"]

        # Get it
        response = client.get(
            f"/api/hotels/{hotel_id}",
            headers=headers_admin
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["id"] == hotel_id
        assert data["code"] == "DETAIL001"

    def test_get_nonexistent_hotel_fails(self, headers_admin):
        """Test that getting nonexistent hotel fails"""
        response = client.get(
            "/api/hotels/99999",
            headers=headers_admin
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestHotelUpdate:
    """Test updating hotels"""

    def test_update_hotel_as_admin(self, headers_admin):
        """Test updating hotel as admin"""
        # Create a hotel
        create_response = client.post(
            "/api/hotels",
            json={
                "name": "Original Name",
                "code": "UPDATE001",
                "city": "Old City",
            },
            headers=headers_admin
        )
        hotel_id = create_response.json()["id"]

        # Update it
        response = client.put(
            f"/api/hotels/{hotel_id}",
            json={
                "name": "Updated Name",
                "city": "New City",
            },
            headers=headers_admin
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["name"] == "Updated Name"
        assert data["city"] == "New City"
        assert data["code"] == "UPDATE001"  # Code should not change

    def test_update_hotel_as_manager(self, headers_manager):
        """Test updating hotel as manager"""
        # Create hotel as admin first
        client.post(
            "/api/hotels",
            json={
                "name": "Manager Update",
                "code": "MGRUPD001",
            },
            headers=headers_manager
        )

        response = client.post(
            "/api/hotels",
            json={
                "name": "Temp",
                "code": "MGRUPD002",
            },
            headers=headers_manager
        )
        hotel_id = response.json()["id"]

        # Manager can update
        response = client.put(
            f"/api/hotels/{hotel_id}",
            json={"name": "Updated"},
            headers=headers_manager
        )

        assert response.status_code == status.HTTP_200_OK

    def test_update_hotel_as_reception_fails(self, headers_admin, headers_reception):
        """Test that reception cannot update hotels"""
        # Create hotel as admin
        create_response = client.post(
            "/api/hotels",
            json={
                "name": "Reception Update Test",
                "code": "RECUPD001",
            },
            headers=headers_admin
        )
        hotel_id = create_response.json()["id"]

        # Reception tries to update
        response = client.put(
            f"/api/hotels/{hotel_id}",
            json={"name": "Should Fail"},
            headers=headers_reception
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN


class TestHotelDelete:
    """Test deleting (deactivating) hotels"""

    def test_deactivate_hotel_as_admin(self, headers_admin):
        """Test deactivating hotel as admin"""
        # Create hotel
        create_response = client.post(
            "/api/hotels",
            json={
                "name": "Deactivate Test",
                "code": "DEACT001",
            },
            headers=headers_admin
        )
        hotel_id = create_response.json()["id"]

        # Deactivate it
        response = client.delete(
            f"/api/hotels/{hotel_id}",
            headers=headers_admin
        )

        assert response.status_code == status.HTTP_200_OK

        # Verify it's not in list anymore
        list_response = client.get(
            "/api/hotels",
            headers=headers_admin
        )
        hotels = list_response.json()
        assert not any(h["id"] == hotel_id for h in hotels)

    def test_delete_hotel_as_reception_fails(self, headers_admin, headers_reception):
        """Test that reception cannot delete hotels"""
        # Create hotel as admin
        create_response = client.post(
            "/api/hotels",
            json={
                "name": "Reception Delete Test",
                "code": "RECDEL001",
            },
            headers=headers_admin
        )
        hotel_id = create_response.json()["id"]

        # Reception tries to delete
        response = client.delete(
            f"/api/hotels/{hotel_id}",
            headers=headers_reception
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN


class TestHotelReactivation:
    """Test reactivating deactivated hotels"""

    def test_reactivate_hotel(self, headers_admin):
        """Test reactivating a deactivated hotel"""
        # Create and deactivate hotel
        create_response = client.post(
            "/api/hotels",
            json={
                "name": "Reactivate Test",
                "code": "REACTIV001",
            },
            headers=headers_admin
        )
        hotel_id = create_response.json()["id"]

        client.delete(
            f"/api/hotels/{hotel_id}",
            headers=headers_admin
        )

        # Reactivate it
        response = client.put(
            f"/api/hotels/{hotel_id}",
            json={"is_active": True},
            headers=headers_admin
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["is_active"] is True


class TestHotelSecurity:
    """Test security aspects of hotel management"""

    def test_response_does_not_expose_sensitive_data(self, headers_admin):
        """Test that response doesn't expose sensitive data"""
        response = client.post(
            "/api/hotels",
            json={
                "name": "Security Test",
                "code": "SEC001",
            },
            headers=headers_admin
        )

        data = response.json()

        # Should not contain sensitive data
        assert "password" not in data
        assert "hashed_password" not in data
        assert "secret" not in data
        assert "token" not in data

        # Should contain expected fields
        assert "id" in data
        assert "name" in data
        assert "code" in data