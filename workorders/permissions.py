from rest_framework.permissions import BasePermission

class IsProductionMember(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return request.user.groups.filter(name='Production').exists()

class IsQualityControlMember(BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        return request.user.groups.filter(name='Quality Control').exists()


class WorkOrderPermission(BasePermission):
    """Require production membership for creating or editing work orders."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in ('GET', 'HEAD', 'OPTIONS'):
            return True
        if request.method in ('POST', 'PUT', 'PATCH'):
            return IsProductionMember().has_permission(request, view)
        return False
