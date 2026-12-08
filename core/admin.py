from django.contrib import admin
from django.db import transaction
from .models import Profile, NeedRequest, Donation, VolunteerAssignment, DeliveryProof, Notification
from .notifications import notify

@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "district", "is_verified")
    list_filter = ("role", "is_verified", "district")
    search_fields = ("user__username", "user__email", "phone")
    list_editable = ("is_verified",)

@admin.register(NeedRequest)
class NeedRequestAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "beneficiary_group", "district", "urgency", "is_emergency", "status", "created_at")
    list_filter = ("status", "category", "urgency", "is_emergency", "district")
    search_fields = ("title", "description", "district", "created_by__username", "beneficiary_group")
    actions = ["verify_selected", "reject_selected", "create_delivery_assignments", "mark_fulfilled"]

    @admin.action(description="Verify selected requests and open volunteer assignments")
    def verify_selected(self, request, queryset):
        for need in queryset.select_related("created_by"):
            if need.status == "REJECTED":
                continue
            need.status = "VERIFIED"
            need.save(update_fields=["status", "updated_at"])
            with transaction.atomic():
                assignment, created = VolunteerAssignment.objects.get_or_create(need=need, status="OPEN", volunteer__isnull=True)
                if created:
                    pledges = Donation.objects.filter(need=need, donation_type="ITEM", status="PLEDGED")
                    assignment.donations.set(pledges)
            notify(need.created_by, "Your request is verified", f"Your request '{need.title}' is now visible to the community. Volunteer coordination is open.", f"/needs/{need.pk}/")

    @admin.action(description="Reject selected requests")
    def reject_selected(self, request, queryset):
        for need in queryset.select_related("created_by"):
            need.status = "REJECTED"
            need.save(update_fields=["status", "updated_at"])
            VolunteerAssignment.objects.filter(need=need, status="OPEN", volunteer__isnull=True).update(status="CANCELLED")
            notify(need.created_by, "Your request needs attention", f"Your request '{need.title}' was not approved. Please contact the NeedMatch BD team for details.", "/dashboard/")

    @admin.action(description="Mark selected requests as fulfilled")
    def mark_fulfilled(self, request, queryset):
        updated = queryset.filter(status="VERIFIED").update(status="FULFILLED")
        self.message_user(request, f"Marked {updated} verified request(s) as fulfilled.")

    @admin.action(description="Create volunteer assignments for verified requests")
    def create_delivery_assignments(self, request, queryset):
        count = 0
        for need in queryset.filter(status="VERIFIED"):
            assignment, created = VolunteerAssignment.objects.get_or_create(need=need, status="OPEN", volunteer__isnull=True)
            if created:
                assignment.donations.set(Donation.objects.filter(need=need, donation_type="ITEM", status="PLEDGED"))
                count += 1
        self.message_user(request, f"Created {count} open volunteer assignment(s).")

@admin.register(Donation)
class DonationAdmin(admin.ModelAdmin):
    list_display = ("id", "donor", "need", "donation_type", "amount", "status", "created_at")
    list_filter = ("status", "donation_type", "created_at")
    search_fields = ("tran_id", "donor__username", "need__title")
    readonly_fields = ("tran_id", "val_id", "gateway_payload", "paid_at")

@admin.register(VolunteerAssignment)
class VolunteerAssignmentAdmin(admin.ModelAdmin):
    list_display = ("need", "volunteer", "status", "created_at", "accepted_at", "delivered_at")
    list_filter = ("status",)
    search_fields = ("need__title", "volunteer__username")
    filter_horizontal = ("donations",)
    actions = ["reopen_selected"]

    @admin.action(description="Reopen selected assignments")
    def reopen_selected(self, request, queryset):
        queryset.update(status="OPEN", volunteer=None, accepted_at=None, picked_up_at=None, delivered_at=None)

@admin.register(DeliveryProof)
class DeliveryProofAdmin(admin.ModelAdmin):
    list_display = ("assignment", "submitted_at")
    readonly_fields = ("submitted_at",)

@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "title", "is_read", "created_at")
    list_filter = ("is_read", "created_at")
    search_fields = ("user__username", "title", "message")
    readonly_fields = ("created_at",)
