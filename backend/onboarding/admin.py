from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (
    ActivityEvent, AIReviewSummary, ApprovalDecision, OnboardingRequest,
    Review, Supplier, SupplierDocument, User, VerificationResult,
)


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "email", "role", "department", "is_staff")
    fieldsets = UserAdmin.fieldsets + (("Role", {"fields": ("role", "department")}),)


class DocumentInline(admin.TabularInline):
    model = SupplierDocument
    extra = 0


class ReviewInline(admin.TabularInline):
    model = Review
    extra = 0


class ActivityInline(admin.TabularInline):
    model = ActivityEvent
    extra = 0
    readonly_fields = ("event_type", "description", "actor", "created_at")


@admin.register(OnboardingRequest)
class OnboardingRequestAdmin(admin.ModelAdmin):
    list_display = ("reference", "supplier", "stage", "risk_level", "requesting_department", "created_at")
    list_filter = ("stage", "risk_level")
    search_fields = ("reference", "supplier__legal_name")
    inlines = [DocumentInline, ReviewInline, ActivityInline]


admin.site.register(Supplier)
admin.site.register(VerificationResult)
admin.site.register(ApprovalDecision)
admin.site.register(AIReviewSummary)
