# Initial schema for a fresh NeedMatch BD installation.
import decimal
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="Profile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("role", models.CharField(choices=[("DONOR", "Donor"), ("RECIPIENT", "Recipient"), ("VOLUNTEER", "Volunteer"), ("ORGANIZATION", "Organization")], default="DONOR", max_length=20)),
                ("phone", models.CharField(blank=True, max_length=30)),
                ("district", models.CharField(blank=True, max_length=100)),
                ("organization_name", models.CharField(blank=True, max_length=180)),
                ("is_verified", models.BooleanField(default=False)),
                ("preferred_categories", models.JSONField(blank=True, default=list)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="profile", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name="NeedRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=180)),
                ("category", models.CharField(choices=[("FOOD", "Food"), ("CLOTHES", "Clothing"), ("EDUCATION", "Education"), ("MEDICAL", "Medical support"), ("SHELTER", "Shelter"), ("OTHER", "Other")], max_length=20)),
                ("description", models.TextField()),
                ("beneficiary_group", models.CharField(blank=True, max_length=120)),
                ("district", models.CharField(max_length=100)),
                ("upazila", models.CharField(blank=True, max_length=100)),
                ("quantity_needed", models.CharField(blank=True, max_length=120)),
                ("money_goal", models.DecimalField(decimal_places=2, default=decimal.Decimal("0.00"), max_digits=10)),
                ("money_raised", models.DecimalField(decimal_places=2, default=decimal.Decimal("0.00"), max_digits=10)),
                ("urgency", models.CharField(choices=[("NORMAL", "Normal"), ("HIGH", "High"), ("EMERGENCY", "Emergency")], default="NORMAL", max_length=12)),
                ("is_emergency", models.BooleanField(default=False)),
                ("status", models.CharField(choices=[("PENDING", "Awaiting verification"), ("VERIFIED", "Verified"), ("FULFILLED", "Fulfilled"), ("REJECTED", "Rejected")], default="PENDING", max_length=12)),
                ("proof_document", models.FileField(blank=True, null=True, upload_to="request_proofs/")),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="need_requests", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-is_emergency", "-created_at"]},
        ),
        migrations.CreateModel(
            name="Donation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("donation_type", models.CharField(choices=[("MONEY", "Money"), ("ITEM", "Physical item")], default="MONEY", max_length=10)),
                ("amount", models.DecimalField(decimal_places=2, default=decimal.Decimal("0.00"), max_digits=10)),
                ("item_description", models.CharField(blank=True, max_length=240)),
                ("status", models.CharField(choices=[("PENDING", "Pending"), ("PAID", "Paid"), ("PLEDGED", "Pledged"), ("DELIVERED", "Delivered"), ("FAILED", "Failed"), ("CANCELLED", "Cancelled")], default="PENDING", max_length=12)),
                ("tran_id", models.CharField(blank=True, max_length=80, unique=True)),
                ("val_id", models.CharField(blank=True, max_length=100)),
                ("gateway_status", models.CharField(blank=True, max_length=40)),
                ("gateway_payload", models.JSONField(blank=True, default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("paid_at", models.DateTimeField(blank=True, null=True)),
                ("donor", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="donations", to=settings.AUTH_USER_MODEL)),
                ("need", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="donations", to="core.needrequest")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="VolunteerAssignment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("OPEN", "Open"), ("ACCEPTED", "Accepted"), ("PICKED_UP", "Picked up"), ("DELIVERED", "Delivered"), ("CANCELLED", "Cancelled")], default="OPEN", max_length=12)),
                ("note", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("accepted_at", models.DateTimeField(blank=True, null=True)),
                ("picked_up_at", models.DateTimeField(blank=True, null=True)),
                ("delivered_at", models.DateTimeField(blank=True, null=True)),
                ("need", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="assignments", to="core.needrequest")),
                ("volunteer", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="assignments", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.AddField(
            model_name="volunteerassignment", name="donations",
            field=models.ManyToManyField(blank=True, related_name="volunteer_assignments", to="core.donation"),
        ),
        migrations.CreateModel(
            name="DeliveryProof",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("image", models.ImageField(upload_to="delivery_proofs/")),
                ("note", models.CharField(blank=True, max_length=250)),
                ("submitted_at", models.DateTimeField(auto_now_add=True)),
                ("assignment", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="proof", to="core.volunteerassignment")),
            ],
        ),
        migrations.CreateModel(
            name="Notification",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=180)),
                ("message", models.TextField()),
                ("url", models.CharField(blank=True, max_length=300)),
                ("is_read", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="notifications", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),
    ]
