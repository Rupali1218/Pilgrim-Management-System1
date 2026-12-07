from rest_framework.permissions import BasePermission


class IsStaffRole(BasePermission):
    """Admin or operations staff."""

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.is_staff_role)
