"""Round 1 — Phase 7.3 args-model validation tests only."""
import pytest
from pydantic import ValidationError

from backend.app.tools.definitions.actions import (
    RoomStatusUpdateArgs,
    HousekeepingTaskCreateArgs,
    HousekeepingTaskUpdateArgs,
    MaintenanceRequestCreateArgs,
    MaintenanceRequestUpdateArgs,
)


class TestRoomStatusUpdateArgs:
    def test_valid(self):
        a = RoomStatusUpdateArgs(room_number="101", status="occupied")
        assert a.status == "occupied"

    @pytest.mark.parametrize("s", ["available", "occupied", "reserved",
                                    "maintenance", "out_of_service"])
    def test_all_valid_statuses(self, s):
        RoomStatusUpdateArgs(room_number="101", status=s)

    def test_invalid_status(self):
        with pytest.raises(ValidationError):
            RoomStatusUpdateArgs(room_number="101", status="fake")

    def test_extra_field_rejected(self):
        with pytest.raises(ValidationError):
            RoomStatusUpdateArgs(room_number="101", status="occupied", hotel_id=9)

    def test_room_number_required(self):
        with pytest.raises(ValidationError):
            RoomStatusUpdateArgs(status="occupied")

    def test_room_number_blank(self):
        with pytest.raises(ValidationError):
            RoomStatusUpdateArgs(room_number="", status="occupied")


class TestHousekeepingTaskCreateArgs:
    def test_minimal(self):
        a = HousekeepingTaskCreateArgs(room_number="101")
        assert a.status is None and a.priority is None and a.notes is None

    def test_full(self):
        a = HousekeepingTaskCreateArgs(
            room_number="101", status="in_progress",
            priority="high", notes="urgent")
        assert a.priority == "high"

    @pytest.mark.parametrize("p", ["low", "normal", "high", "urgent"])
    def test_all_priorities(self, p):
        HousekeepingTaskCreateArgs(room_number="101", priority=p)

    def test_bad_priority(self):
        with pytest.raises(ValidationError):
            HousekeepingTaskCreateArgs(room_number="101", priority="bad")

    def test_bad_status(self):
        with pytest.raises(ValidationError):
            HousekeepingTaskCreateArgs(room_number="101", status="fake")

    def test_extra_field_rejected(self):
        with pytest.raises(ValidationError):
            HousekeepingTaskCreateArgs(room_number="101", hotel_id=9)


class TestHousekeepingTaskUpdateArgs:
    def test_valid_status_only(self):
        HousekeepingTaskUpdateArgs(task_id=5, status="completed")

    def test_valid_priority_only(self):
        HousekeepingTaskUpdateArgs(task_id=5, priority="urgent")

    def test_valid_notes_only(self):
        HousekeepingTaskUpdateArgs(task_id=5, notes="x")

    def test_all_none_rejected(self):
        with pytest.raises(ValidationError):
            HousekeepingTaskUpdateArgs(task_id=5)

    def test_bad_priority(self):
        with pytest.raises(ValidationError):
            HousekeepingTaskUpdateArgs(task_id=5, priority="bad")

    def test_extra_field_rejected(self):
        with pytest.raises(ValidationError):
            HousekeepingTaskUpdateArgs(task_id=5, status="completed", hotel_id=9)

    def test_task_id_required(self):
        with pytest.raises(ValidationError):
            HousekeepingTaskUpdateArgs(status="completed")

    def test_task_id_positive(self):
        with pytest.raises(ValidationError):
            HousekeepingTaskUpdateArgs(task_id=0, status="completed")


class TestMaintenanceRequestCreateArgs:
    def test_minimal(self):
        MaintenanceRequestCreateArgs(room_number="101")

    def test_full(self):
        a = MaintenanceRequestCreateArgs(
            room_number="101", priority="urgent", notes="leak")
        assert a.priority == "urgent"

    def test_bad_priority(self):
        with pytest.raises(ValidationError):
            MaintenanceRequestCreateArgs(room_number="101", priority="bad")

    def test_extra_field_rejected(self):
        with pytest.raises(ValidationError):
            MaintenanceRequestCreateArgs(room_number="101", hotel_id=9)


class TestMaintenanceRequestUpdateArgs:
    def test_valid(self):
        MaintenanceRequestUpdateArgs(task_id=5, status="in_progress")

    def test_all_none_rejected(self):
        with pytest.raises(ValidationError):
            MaintenanceRequestUpdateArgs(task_id=5)

    def test_bad_status(self):
        with pytest.raises(ValidationError):
            MaintenanceRequestUpdateArgs(task_id=5, status="fake")

    def test_extra_field_rejected(self):
        with pytest.raises(ValidationError):
            MaintenanceRequestUpdateArgs(task_id=5, status="completed", hotel_id=9)
