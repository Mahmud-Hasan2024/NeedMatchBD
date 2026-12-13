from django.conf import settings
from django.db import models
from django.utils import timezone
from decimal import Decimal
import uuid

class Profile(models.Model):
    ROLE_CHOICES = [
        ("DONOR", "Donor"), ("RECIPIENT", "Recipient"),
        ("VOLUNTEER", "Volunteer"), ("ORGANIZATION", "Organization"),
    ]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="DONOR")
    phone = models.CharField(max_length=30, blank=True)
    district = models.CharField(max_length=100, blank=True)
    organization_name = models.CharField(max_length=180, blank=True)
    is_verified = models.BooleanField(default=False)
    preferred_categories = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} ({self.role})"

class NeedRequest(models.Model):
    CATEGORIES = [
        ("FOOD", "Food"), ("CLOTHES", "Clothing"), ("EDUCATION", "Education"),
        ("MEDICAL", "Medical support"), ("SHELTER", "Shelter"), ("OTHER", "Other"),
    ]
    URGENCY = [("NORMAL", "Normal"), ("HIGH", "High"), ("EMERGENCY", "Emergency")]
    STATUS = [("PENDING", "Awaiting verification"), ("VERIFIED", "Verified"),
              ("FULFILLED", "Fulfilled"), ("REJECTED", "Rejected")]
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="need_requests")
    title = models.CharField(max_length=180)
    category = models.CharField(max_length=20, choices=CATEGORIES)
    description = models.TextField()
    beneficiary_group = models.CharField(max_length=120, blank=True, help_text="e.g. elderly people, students, vulnerable families")
    district = models.CharField(max_length=100)
    upazila = models.CharField(max_length=100, blank=True)
    quantity_needed = models.CharField(max_length=120, blank=True, help_text="e.g. 30 food packs")
    money_goal = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    money_raised = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    urgency = models.CharField(max_length=12, choices=URGENCY, default="NORMAL")
    is_emergency = models.BooleanField(default=False)
    status = models.CharField(max_length=12, choices=STATUS, default="PENDING")
    proof_document = models.FileField(upload_to="request_proofs/", blank=True, null=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_emergency", "-created_at"]

    def __str__(self):
        return self.title

    @property
    def progress(self):
        if not self.money_goal:
            return 0
        return min(100, int((self.money_raised / self.money_goal) * 100))

class Donation(models.Model):
    TYPES = [("MONEY", "Money"), ("ITEM", "Physical item")]
    STATUSES = [("PENDING", "Pending"), ("PAID", "Paid"), ("PLEDGED", "Pledged"),
                ("DELIVERED", "Delivered"), ("FAILED", "Failed"), ("CANCELLED", "Cancelled")]
    donor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="donations")
    need = models.ForeignKey(NeedRequest, on_delete=models.PROTECT, related_name="donations")
    donation_type = models.CharField(max_length=10, choices=TYPES, default="MONEY")
    amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    item_description = models.CharField(max_length=240, blank=True)
    status = models.CharField(max_length=12, choices=STATUSES, default="PENDING")
    tran_id = models.CharField(max_length=80, unique=True, blank=True)
    val_id = models.CharField(max_length=100, blank=True)
    gateway_status = models.CharField(max_length=40, blank=True)
    gateway_payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Donation #{self.pk} - {self.status}"

    def save(self, *args, **kwargs):
        if not self.tran_id:
            self.tran_id = f"NMD{uuid.uuid4().hex[:24].upper()}"
        super().save(*args, **kwargs)

class VolunteerAssignment(models.Model):
    STATUS = [("OPEN", "Open"), ("ACCEPTED", "Accepted"), ("PICKED_UP", "Picked up"),
              ("DELIVERED", "Delivered"), ("CANCELLED", "Cancelled")]
    need = models.ForeignKey(NeedRequest, on_delete=models.CASCADE, related_name="assignments")
    volunteer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="assignments")
    donations = models.ManyToManyField(Donation, blank=True, related_name="volunteer_assignments")
    status = models.CharField(max_length=12, choices=STATUS, default="OPEN")
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    picked_up_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

class DeliveryProof(models.Model):
    assignment = models.OneToOneField(VolunteerAssignment, on_delete=models.CASCADE, related_name="proof")
    image = models.ImageField(upload_to="delivery_proofs/")
    note = models.CharField(max_length=250, blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    title = models.CharField(max_length=180)
    message = models.TextField()
    url = models.CharField(max_length=300, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user}: {self.title}"
