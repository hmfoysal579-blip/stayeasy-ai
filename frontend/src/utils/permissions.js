// Phase 10.2 — Frontend permissions mirroring backend/app/security/permissions.py
export const ROLE_PERMISSIONS = {
  admin: [
    "user.view", "user.create", "user.update", "user.delete",
    "hotel.view", "hotel.create", "hotel.update", "hotel.delete",
    "room.view", "room.create", "room.update", "room.delete",
    "guest.view", "guest.create", "guest.update", "guest.delete",
    "reservation.view", "reservation.create", "reservation.update", "reservation.cancel",
    "housekeeping.view", "housekeeping.update",
    "maintenance.view", "maintenance.create", "maintenance.update",
    "restaurant.view", "restaurant.create", "restaurant.update",
    "report.view", "report.export",
    "notification.view", "notification.create", "notification.update",
    "room_service.view", "room_service.create", "room_service.update",
    "complaint.view", "complaint.create", "complaint.update",
  ],
  manager: [
    "user.view",
    "hotel.view", "hotel.create", "hotel.update", "hotel.delete",
    "room.view", "room.create", "room.update",
    "guest.view", "guest.create", "guest.update",
    "reservation.view", "reservation.create", "reservation.update", "reservation.cancel",
    "housekeeping.view", "housekeeping.update",
    "maintenance.view", "maintenance.create", "maintenance.update",
    "restaurant.view", "restaurant.create", "restaurant.update",
    "report.view", "report.export",
    "notification.view", "notification.create", "notification.update",
    "room_service.view", "room_service.create", "room_service.update",
    "complaint.view", "complaint.create", "complaint.update",
  ],
  reception: [
    "hotel.view",
    "room.view",
    "guest.view", "guest.create", "guest.update",
    "reservation.view", "reservation.create", "reservation.update", "reservation.cancel",
    "notification.view", "notification.create", "notification.update",
    "room_service.view", "room_service.create",
    "complaint.view", "complaint.create", "complaint.update",
  ],
  housekeeping: [
    "room.view",
    "housekeeping.view", "housekeeping.update",
    "notification.view", "notification.update",
  ],
  maintenance: [
    "room.view",
    "maintenance.view", "maintenance.create", "maintenance.update",
    "notification.view", "notification.update",
  ],
  restaurant: [
    "restaurant.view", "restaurant.create", "restaurant.update",
    "notification.view", "notification.update",
    "room_service.view", "room_service.update",
  ],
  guest: [
    "room.view",
    "notification.view", "notification.update",
  ]
};

export function hasPermission(role, permission) {
  if (!role || !ROLE_PERMISSIONS[role]) return false;
  return ROLE_PERMISSIONS[role].includes(permission);
}

// Define what permission is required to view each page
export const PAGE_PERMISSIONS = {
  dashboard: null, // everyone authenticated
  chat: null, // everyone authenticated
  analytics: "report.view",
  reception: "reservation.view",
  housekeeping: "housekeeping.view",
  maintenance: "maintenance.view",
  restaurant: "restaurant.view",
  guest_experience: "complaint.view", // or guest.view
  audit: "report.view",
  confirmations: "report.view",
  users: "user.view",
};
