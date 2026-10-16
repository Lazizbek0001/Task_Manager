from django.contrib import admin

from approvals.models import ApprovalRoute, ApprovalStep, PlannedDelivery, Signature


class ApprovalStepInline(admin.TabularInline):
    model = ApprovalStep
    extra = 0
    fields = ("order", "kind", "profile", "is_strict", "status", "comment", "decided_at")


@admin.register(ApprovalRoute)
class ApprovalRouteAdmin(admin.ModelAdmin):
    list_display = ("document", "status", "round", "started_at", "finished_at")
    list_filter = ("status",)
    inlines = [ApprovalStepInline]


@admin.register(Signature)
class SignatureAdmin(admin.ModelAdmin):
    list_display = ("document", "signer", "backend", "is_legal", "signed_at")
    readonly_fields = [f.name for f in Signature._meta.fields]


@admin.register(PlannedDelivery)
class PlannedDeliveryAdmin(admin.ModelAdmin):
    list_display = ("document", "profile", "purpose")
