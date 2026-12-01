"""Role checks used by every view. The UI hides controls too, but these are the real guard."""
from rest_framework.permissions import BasePermission

ADMIN, AUDITOR, TECHNICIAN = "admin", "auditor", "technician"


class HasRole(BasePermission):
    roles: tuple = ()
    message = "Your role is not allowed to do this."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_active and user.role in self.roles)


class CanOperateStock(HasRole):
    roles = (ADMIN, TECHNICIAN)
    message = "Only technicians and admins can load or unload pallets."


class CanViewDashboard(HasRole):
    roles = (ADMIN, AUDITOR)
    message = "Only auditors and admins can open the dashboard."


class IsAdminRole(HasRole):
    roles = (ADMIN,)
    message = "Only admins can manage users."
