"""
Permission logic.

The key rule from the brief: a user may only perform actions appropriate to their
role. In particular a reviewer can only complete their own review type, and only an
Approver may approve or reject the whole request. These classes express those rules
so the views stay thin.
"""
from rest_framework import permissions

from .models import Role


class ReadOnly(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.method in permissions.SAFE_METHODS


class IsRequesterOrStaff(permissions.BasePermission):
    """Only Requesters (or admins) may create onboarding requests."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        if view.action == "create":
            return request.user.role in (Role.REQUESTER, Role.ADMIN)
        return True


class CanCompleteReview(permissions.BasePermission):
    """A reviewer may only act on a review matching their own role."""

    def has_object_permission(self, request, view, obj):
        # obj is a Review
        if request.user.role == Role.ADMIN:
            return True
        return request.user.role == obj.review_type


class CanDecide(permissions.BasePermission):
    """Only an Approver (or admin) may record an approval decision."""

    def has_permission(self, request, view):
        return request.user.role in (Role.APPROVER, Role.ADMIN)
