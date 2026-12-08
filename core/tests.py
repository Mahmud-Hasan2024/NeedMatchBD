from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from .models import Profile, NeedRequest, Donation, VolunteerAssignment
from .matching import recommended_needs_for

User = get_user_model()


class NeedMatchWorkflowTests(TestCase):
    def setUp(self):
        self.donor = User.objects.create_user(username="donor", password="test-pass-123")
        self.donor.profile.role = "DONOR"
        self.donor.profile.district = "Dhaka"
        self.donor.profile.preferred_categories = ["FOOD"]
        self.donor.profile.save()
        self.recipient = User.objects.create_user(username="recipient", password="test-pass-123")
        self.recipient.profile.role = "RECIPIENT"
        self.recipient.profile.save()

    def test_new_request_is_not_public_until_verified(self):
        need = NeedRequest.objects.create(created_by=self.recipient, title="Food packs", category="FOOD",
            description="Food support needed", district="Dhaka")
        self.assertEqual(need.status, "PENDING")

    def test_matching_prioritizes_same_district_and_preferred_category(self):
        need = NeedRequest.objects.create(created_by=self.recipient, title="Food packs", category="FOOD",
            description="Food support needed", district="Dhaka", status="VERIFIED")
        ranked = recommended_needs_for(self.donor)
        self.assertEqual(ranked[0].pk, need.pk)
        self.assertIn("Same district", ranked[0].match_reasons)
        self.assertIn("Preferred category", ranked[0].match_reasons)

    def test_money_progress_is_capped_at_100(self):
        need = NeedRequest.objects.create(created_by=self.recipient, title="School support", category="EDUCATION",
            description="Books", district="Dhaka", money_goal=Decimal("100.00"), money_raised=Decimal("125.00"))
        self.assertEqual(need.progress, 100)

    def test_open_assignment_starts_unclaimed(self):
        need = NeedRequest.objects.create(created_by=self.recipient, title="Blankets", category="SHELTER",
            description="Blankets", district="Sylhet", status="VERIFIED")
        assignment = VolunteerAssignment.objects.create(need=need)
        self.assertEqual(assignment.status, "OPEN")
        self.assertIsNone(assignment.volunteer)
