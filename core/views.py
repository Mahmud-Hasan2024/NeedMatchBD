import uuid
import csv
from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth import login, get_user_model
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.conf import settings
from django.db import transaction
from django.db.models import Sum, Q, F, Count
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseForbidden
from django.shortcuts import render, redirect, get_object_or_404
from django.core.paginator import Paginator
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from .forms import SignupForm, NeedRequestForm, MoneyDonationForm, ItemDonationForm, DeliveryProofForm, ProfilePreferencesForm
from .models import NeedRequest, Donation, VolunteerAssignment, DeliveryProof, Profile, Notification
from .notifications import notify
from .sslcommerz import initiate_session, validate_transaction
from .matching import recommended_needs_for
from .permissions import roles_required

def home(request):
    needs = NeedRequest.objects.filter(status="VERIFIED").order_by("-is_emergency", "-created_at")[:6]
    stats = {
        "needs": NeedRequest.objects.filter(status="VERIFIED").count(),
        "donations": Donation.objects.filter(status__in=["PAID", "DELIVERED"]).count(),
        "raised": Donation.objects.filter(status="PAID").aggregate(v=Sum("amount"))["v"] or 0,
    }
    return render(request, "core/home.html", {"needs": needs, "stats": stats})

def need_list(request):
    qs = NeedRequest.objects.filter(status="VERIFIED")
    q = request.GET.get("q", "").strip()
    category = request.GET.get("category", "")
    district = request.GET.get("district", "").strip()
    urgency = request.GET.get("urgency", "")
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(district__icontains=q))
    if category:
        qs = qs.filter(category=category)
    if district:
        qs = qs.filter(district__icontains=district)
    if urgency in ("NORMAL", "HIGH", "EMERGENCY"):
        qs = qs.filter(urgency=urgency)
    page_obj = Paginator(qs, 9).get_page(request.GET.get("page"))
    return render(request, "core/need_list.html", {
        "needs": page_obj, "page_obj": page_obj, "q": q, "category": category, "district": district, "urgency": urgency,
        "categories": NeedRequest.CATEGORIES
    })

def need_detail(request, pk):
    need = get_object_or_404(NeedRequest, pk=pk, status="VERIFIED")
    return render(request, "core/need_detail.html", {"need": need})

def signup(request):
    if request.method == "POST":
        form = SignupForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Welcome to NeedMatch BD. Your account is ready.")
            return redirect("dashboard")
    else:
        form = SignupForm()
    return render(request, "core/form_page.html", {"form": form, "heading": "Create your account",
        "intro": "Join a community where help reaches people who need it."})

@login_required
def dashboard(request):
    # Django administrators are separate from the four public account roles.
    # Check this before creating/reading a donor Profile so superusers receive
    # an administrator workspace instead of the default Donor dashboard.
    if request.user.is_superuser:
        context = {
            "pending_needs": NeedRequest.objects.filter(status="PENDING").select_related("created_by").order_by("-created_at")[:20],
            "pending_count": NeedRequest.objects.filter(status="PENDING").count(),
            "verified_count": NeedRequest.objects.filter(status="VERIFIED").count(),
            "rejected_count": NeedRequest.objects.filter(status="REJECTED").count(),
            "user_count": get_user_model().objects.count(),
            "donation_count": Donation.objects.count(),
            "unread_notifications": request.user.notifications.filter(is_read=False).count(),
        }
        return render(request, "core/admin_dashboard.html", context)

    profile, _ = Profile.objects.get_or_create(user=request.user)
    role = profile.role
    context = {"profile": profile, "role": role, "unread_notifications": request.user.notifications.filter(is_read=False).count()}
    if role == "DONOR":
        context.update({
            "donations": Donation.objects.filter(donor=request.user).select_related("need")[:10],
            "recommendations": recommended_needs_for(request.user),
            "donation_totals": Donation.objects.filter(donor=request.user, status="PAID").aggregate(total=Sum("amount"))["total"] or 0,
            "paid_count": Donation.objects.filter(donor=request.user, status="PAID").count(),
        })
    elif role == "RECIPIENT":
        context.update({
            "my_needs": NeedRequest.objects.filter(created_by=request.user),
            "received_donations": Donation.objects.filter(need__created_by=request.user, status__in=["PAID", "PLEDGED", "DELIVERED"]).select_related("need", "donor")[:10],
            "active_assignments": VolunteerAssignment.objects.filter(need__created_by=request.user).exclude(status__in=["DELIVERED", "CANCELLED"]).select_related("need", "volunteer"),
        })
    elif role == "VOLUNTEER":
        context.update({
            "assignments": VolunteerAssignment.objects.filter(volunteer=request.user).select_related("need").prefetch_related("donations"),
            "open_assignments": VolunteerAssignment.objects.filter(status="OPEN", volunteer__isnull=True).select_related("need")[:8],
            "completed_count": VolunteerAssignment.objects.filter(volunteer=request.user, status="DELIVERED").count(),
        })
    elif role == "ORGANIZATION":
        context.update({
            "my_needs": NeedRequest.objects.filter(created_by=request.user),
            "donations": Donation.objects.filter(need__created_by=request.user).select_related("need", "donor")[:12],
            "assignments": VolunteerAssignment.objects.filter(need__created_by=request.user).select_related("need", "volunteer"),
        })
    return render(request, "core/dashboard.html", context)


# Website-native administrator workspace (superusers only).
def _admin_only(request):
    if not request.user.is_authenticated or not request.user.is_superuser:
        messages.error(request, "Administrator access is required.")
        return False
    return True

def admin_requests(request):
    if not _admin_only(request): return redirect("dashboard")
    qs = NeedRequest.objects.select_related("created_by").all()
    status = request.GET.get("status", "")
    q = request.GET.get("q", "").strip()
    if status in dict(NeedRequest.STATUS): qs = qs.filter(status=status)
    if q: qs = qs.filter(Q(title__icontains=q) | Q(district__icontains=q) | Q(created_by__username__icontains=q))
    if request.method == "POST":
        need = get_object_or_404(NeedRequest, pk=request.POST.get("need_id"))
        action = request.POST.get("action")
        if action == "verify" and need.status == "PENDING":
            need.status = "VERIFIED"; need.save(update_fields=["status", "updated_at"])
            assignment, created = VolunteerAssignment.objects.get_or_create(need=need, status="OPEN", volunteer__isnull=True)
            if created: assignment.donations.set(Donation.objects.filter(need=need, donation_type="ITEM", status="PLEDGED"))
            notify(need.created_by, "Your request is verified", f"Your request '{need.title}' is now visible to the community. Volunteer coordination is open.", f"/needs/{need.pk}/")
            messages.success(request, "Request approved and published.")
        elif action == "reject" and need.status == "PENDING":
            need.status = "REJECTED"; need.save(update_fields=["status", "updated_at"])
            VolunteerAssignment.objects.filter(need=need, status="OPEN", volunteer__isnull=True).update(status="CANCELLED")
            notify(need.created_by, "Your request needs attention", f"Your request '{need.title}' was not approved. Please contact the NeedMatch BD team for details.", "/dashboard/")
            messages.success(request, "Request rejected.")
        elif action == "fulfill" and need.status == "VERIFIED":
            need.status = "FULFILLED"; need.save(update_fields=["status", "updated_at"]); messages.success(request, "Request marked fulfilled.")
        else: messages.error(request, "That action is not available for this request.")
        return redirect("admin_requests")
    page_obj = Paginator(qs, 15).get_page(request.GET.get("page"))
    return render(request, "core/admin_requests.html", {"items": page_obj, "page_obj": page_obj, "status": status, "q": q, "statuses": NeedRequest.STATUS})

def admin_profiles(request):
    if not _admin_only(request): return redirect("dashboard")
    qs = Profile.objects.select_related("user").all()
    q = request.GET.get("q", "").strip(); role = request.GET.get("role", "")
    if q: qs = qs.filter(Q(user__username__icontains=q) | Q(user__email__icontains=q) | Q(phone__icontains=q))
    if role in dict(Profile.ROLE_CHOICES): qs = qs.filter(role=role)
    if request.method == "POST":
        profile = get_object_or_404(Profile, pk=request.POST.get("profile_id"))
        new_role = request.POST.get("role")
        if new_role in dict(Profile.ROLE_CHOICES):
            profile.role = new_role; profile.is_verified = request.POST.get("is_verified") == "on"; profile.phone = request.POST.get("phone", "")[:30]; profile.district = request.POST.get("district", "")[:100]; profile.save()
            messages.success(request, f"Profile for {profile.user.username} updated.")
        else: messages.error(request, "Invalid account role.")
        return redirect("admin_profiles")
    page_obj = Paginator(qs, 15).get_page(request.GET.get("page"))
    return render(request, "core/admin_profiles.html", {"items": page_obj, "page_obj": page_obj, "q": q, "role": role, "roles": Profile.ROLE_CHOICES})

def admin_donations(request):
    if not _admin_only(request): return redirect("dashboard")
    qs = Donation.objects.select_related("donor", "need").all()
    q = request.GET.get("q", "").strip(); status = request.GET.get("status", "")
    if q: qs = qs.filter(Q(donor__username__icontains=q) | Q(need__title__icontains=q) | Q(tran_id__icontains=q))
    if status in dict(Donation.STATUSES): qs = qs.filter(status=status)
    page_obj = Paginator(qs, 20).get_page(request.GET.get("page"))
    totals = Donation.objects.filter(status="PAID").aggregate(total=Sum("amount"))
    return render(request, "core/admin_donations.html", {"items": page_obj, "page_obj": page_obj, "q": q, "status": status, "statuses": Donation.STATUSES, "paid_total": totals["total"] or 0})

def admin_assignments(request):
    if not _admin_only(request): return redirect("dashboard")
    qs = VolunteerAssignment.objects.select_related("need", "volunteer").prefetch_related("donations").all()
    q = request.GET.get("q", "").strip(); status = request.GET.get("status", "")
    if q: qs = qs.filter(Q(need__title__icontains=q) | Q(volunteer__username__icontains=q))
    if status in dict(VolunteerAssignment.STATUS): qs = qs.filter(status=status)
    if request.method == "POST":
        assignment = get_object_or_404(VolunteerAssignment, pk=request.POST.get("assignment_id"))
        action = request.POST.get("action")
        if action == "reopen":
            assignment.status="OPEN"; assignment.volunteer=None; assignment.accepted_at=None; assignment.picked_up_at=None; assignment.delivered_at=None; assignment.save(); messages.success(request, "Assignment reopened.")
        elif action == "assign":
            volunteer_id=request.POST.get("volunteer_id")
            volunteer=get_object_or_404(get_user_model(), pk=volunteer_id, profile__role="VOLUNTEER", profile__is_verified=True, is_active=True)
            assignment.volunteer=volunteer; assignment.status="ACCEPTED"; assignment.accepted_at=timezone.now(); assignment.save(); notify(volunteer, "A delivery assignment was assigned to you", assignment.need.title, "/volunteers/"); messages.success(request, "Verified volunteer assigned.")
        else: messages.error(request, "Unknown assignment action.")
        return redirect("admin_assignments")
    volunteers = get_user_model().objects.filter(is_active=True, profile__role="VOLUNTEER", profile__is_verified=True).order_by("username")
    page_obj = Paginator(qs, 15).get_page(request.GET.get("page"))
    return render(request, "core/admin_assignments.html", {"items": page_obj, "page_obj": page_obj, "q": q, "status": status, "statuses": VolunteerAssignment.STATUS, "volunteers": volunteers})

def admin_accounts(request):
    if not _admin_only(request): return redirect("dashboard")
    User = get_user_model(); qs = User.objects.all().order_by("-date_joined")
    q = request.GET.get("q", "").strip()
    if q: qs = qs.filter(Q(username__icontains=q) | Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q))
    if request.method == "POST":
        user = get_object_or_404(User, pk=request.POST.get("user_id"))
        if user.is_superuser: messages.error(request, "This page cannot change superuser account status.")
        else:
            user.is_active = request.POST.get("action") == "activate"; user.save(update_fields=["is_active"]); messages.success(request, f"Account {user.username} updated.")
        return redirect("admin_accounts")
    page_obj = Paginator(qs, 20).get_page(request.GET.get("page"))
    return render(request, "core/admin_accounts.html", {"items": page_obj, "page_obj": page_obj, "q": q})

@login_required
@roles_required("RECIPIENT", "ORGANIZATION")
def need_create(request):
    if request.method == "POST":
        form = NeedRequestForm(request.POST, request.FILES)
        if form.is_valid():
            need = form.save(commit=False)
            need.created_by = request.user
            need.status = "PENDING"
            need.save()
            messages.success(request, "Your request was submitted and is awaiting administrator verification.")
            return redirect("dashboard")
    else:
        form = NeedRequestForm()
    return render(request, "core/form_page.html", {"form": form, "heading": "Request assistance",
        "intro": "Share the need clearly. An administrator must verify it before public listing."})

@login_required
def donate_money(request, pk):
    if request.user.profile.role == "RECIPIENT":
        messages.error(request, "Recipient accounts cannot donate to requests.")
        return redirect("dashboard")
    need = get_object_or_404(NeedRequest, pk=pk, status="VERIFIED")
    if need.created_by_id == request.user.id:
        messages.error(request, "You cannot donate to a request created by your own account.")
        return redirect("need_detail", pk=need.pk)
    if request.method == "POST":
        form = MoneyDonationForm(request.POST)
        if form.is_valid():
            amount = form.cleaned_data["amount"]
            if amount < Decimal("10.00") or amount > Decimal("500000.00"):
                form.add_error("amount", "Enter an amount between ৳10 and ৳500,000.")
            else:
                donation = form.save(commit=False)
                donation.donor = request.user
                donation.need = need
                donation.donation_type = "MONEY"
                donation.tran_id = f"NMB{uuid.uuid4().hex[:22].upper()}"
                donation.save()
                try:
                    payload = initiate_session(donation, request)
                    donation.gateway_payload = {"sessionkey": payload.get("sessionkey", "")}
                    donation.save(update_fields=["gateway_payload"])
                    return redirect(payload["GatewayPageURL"])
                except Exception:
                    donation.status = "FAILED"
                    donation.gateway_status = "SESSION_ERROR"
                    donation.save(update_fields=["status", "gateway_status"])

                    messages.error(
                        request,
                        "We couldn't connect to the payment gateway. "
                        "No successful donation was recorded. Please try again later."
                    )

                    return redirect("need_detail", pk=need.pk)
    else:
        form = MoneyDonationForm()
    return render(request, "core/donate.html", {"form": form, "need": need})

@login_required
def donate_item(request, pk):
    if request.user.profile.role == "RECIPIENT":
        messages.error(request, "Recipient accounts cannot create donation pledges.")
        return redirect("dashboard")
    need = get_object_or_404(NeedRequest, pk=pk, status="VERIFIED")
    if need.created_by_id == request.user.id:
        messages.error(request, "You cannot pledge items to a request created by your own account.")
        return redirect("need_detail", pk=need.pk)
    if request.method == "POST":
        form = ItemDonationForm(request.POST)
        if form.is_valid():
            donation = form.save(commit=False)
            donation.donor = request.user
            donation.need = need
            donation.donation_type = "ITEM"
            donation.status = "PLEDGED"
            donation.tran_id = f"NMI{uuid.uuid4().hex[:24].upper()}"
            donation.save()
            assignment = VolunteerAssignment.objects.filter(need=need, status="OPEN", volunteer__isnull=True).first()
            if assignment is None:
                assignment = VolunteerAssignment.objects.create(need=need)
            assignment.donations.add(donation)
            notify(need.created_by, "New item pledge", f"{request.user.username} pledged: {donation.item_description}", f"/needs/{need.pk}/")
            messages.success(request, "Your item donation pledge was recorded. The team will contact you about delivery.")
            return redirect("dashboard")
    else:
        form = ItemDonationForm()
    return render(request, "core/donate.html", {"form": form, "need": need, "is_item": True})

@login_required
def profile_preferences(request):
    profile = request.user.profile
    if request.method == "POST":
        form = ProfilePreferencesForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, "Your profile and matching preferences were updated.")
            return redirect("dashboard")
    else:
        form = ProfilePreferencesForm(instance=profile)
    return render(request, "core/form_page.html", {"form": form, "heading": "Profile & preferences",
        "intro": "Choose the districts and causes you want to support. These help rank relevant requests."})

def _mark_payment(donation, payload):
    if payload.get("status") != "VALID":
        return False
    try:
        amount = Decimal(str(payload.get("amount", "0")))
    except InvalidOperation:
        return False
    if payload.get("tran_id") != donation.tran_id or payload.get("currency") != "BDT":
        return False
    if amount != donation.amount.quantize(Decimal("0.01")):
        return False
    if str(payload.get("risk_level", "0")) == "1":
        donation.gateway_status = "VALID_RISK_REVIEW"
        donation.gateway_payload = {key: payload.get(key) for key in ("status", "tran_id", "val_id", "risk_level", "amount", "currency") if payload.get(key) is not None}
        donation.save(update_fields=["gateway_status", "gateway_payload"])
        return False
    with transaction.atomic():
        locked = Donation.objects.select_for_update().get(pk=donation.pk)
        if locked.status not in ("PAID", "DELIVERED"):
            locked.status = "PAID"
            locked.paid_at = timezone.now()
            locked.val_id = str(payload.get("val_id", ""))
            locked.gateway_status = "VALID"
            locked.gateway_payload = {key: payload.get(key) for key in ("status", "bank_tran_id", "card_type", "card_issuer", "card_brand", "currency", "amount", "tran_id", "val_id") if payload.get(key) is not None}
            locked.save()
            NeedRequest.objects.filter(pk=locked.need_id).update(money_raised=F("money_raised") + locked.amount)
            need = locked.need
            notify(locked.donor, "Donation payment confirmed", f"Your donation of ৳{locked.amount} to {need.title} was verified.", f"/receipts/{locked.pk}/")
            notify(need.created_by, "New verified donation", f"A donation of ৳{locked.amount} was received for {need.title}.", f"/needs/{need.pk}/")
            if locked.donor.email:
                send_mail(
                    subject=f"NeedMatch BD donation receipt #{locked.pk}",
                    message=(f"Thank you for supporting {need.title}.\n\n"
                             f"Receipt: #{locked.pk}\nAmount: BDT {locked.amount}\n"
                             f"Transaction: {locked.tran_id}\nStatus: Verified\n\n"
                             "You can view your receipt by signing in to NeedMatch BD."),
                    from_email=getattr(settings, "DEFAULT_FROM_EMAIL", None),
                    recipient_list=[locked.donor.email], fail_silently=True,
                )
    return True

@csrf_exempt
@login_required
def payment_success(request, pk):
    donation = get_object_or_404(Donation, pk=pk, donor=request.user)
    val_id = request.POST.get("val_id") or request.GET.get("val_id")
    if not val_id:
        messages.warning(request, "Payment returned without a validation reference. We are checking the payment notification.")
        return redirect("dashboard")
    try:
        payload = validate_transaction(val_id)
        if _mark_payment(donation, payload):
            messages.success(request, "Thank you! Your donation payment has been verified.")
        else:
            messages.warning(request, "Payment is not yet confirmed. If money was deducted, please contact support.")
    except Exception:
        messages.error(request, "We could not verify this payment right now. Please check your donation history later.")
    return redirect("dashboard")

@csrf_exempt
@login_required
def payment_fail(request, pk):
    donation = get_object_or_404(Donation, pk=pk, donor=request.user)
    if donation.status != "PAID":
        donation.status = "FAILED"
        donation.gateway_status = "FAILED"
        donation.save(update_fields=["status", "gateway_status"])
    messages.error(request, "The payment was unsuccessful. You can try donating again.")
    return redirect("need_detail", pk=donation.need_id)

@csrf_exempt
@login_required
def payment_cancel(request, pk):
    donation = get_object_or_404(Donation, pk=pk, donor=request.user)
    if donation.status != "PAID":
        donation.status = "CANCELLED"
        donation.gateway_status = "CANCELLED"
        donation.save(update_fields=["status", "gateway_status"])
    messages.info(request, "You cancelled the payment. No successful donation was recorded.")
    return redirect("need_detail", pk=donation.need_id)

@csrf_exempt
@require_POST
def payment_ipn(request):
    tran_id = request.POST.get("tran_id", "")
    val_id = request.POST.get("val_id", "")
    if not tran_id or not val_id:
        return HttpResponseBadRequest("Missing transaction reference")
    donation = get_object_or_404(Donation, tran_id=tran_id)
    try:
        payload = validate_transaction(val_id)
        _mark_payment(donation, payload)
    except Exception:
        return HttpResponse("Validation pending", status=202)
    return HttpResponse("OK")

@login_required
@roles_required("VOLUNTEER")
def volunteer_board(request):
    if not request.user.profile.is_verified:
        messages.warning(request, "Volunteer access is available after an administrator verifies your profile.")
        return redirect("dashboard")
    assignments = VolunteerAssignment.objects.filter(status="OPEN", volunteer__isnull=True, need__status="VERIFIED").select_related("need")
    return render(request, "core/volunteer_board.html", {"assignments": assignments})

@login_required
@require_POST
@roles_required("VOLUNTEER")
def accept_assignment(request, pk):
    if not request.user.profile.is_verified:
        messages.error(request, "Your volunteer profile must be verified before accepting assignments.")
        return redirect("dashboard")
    with transaction.atomic():
        assignment = get_object_or_404(VolunteerAssignment.objects.select_for_update(), pk=pk, status="OPEN", volunteer__isnull=True, need__status="VERIFIED")
        assignment.volunteer = request.user
        assignment.status = "ACCEPTED"
        assignment.accepted_at = timezone.now()
        assignment.save(update_fields=["volunteer", "status", "accepted_at"])
        notify(assignment.need.created_by, "Volunteer accepted your request", f"{request.user.username} accepted the delivery assignment for {assignment.need.title}.", "/dashboard/")
    messages.success(request, "Assignment accepted. Check your dashboard for next steps.")
    return redirect("dashboard")

@login_required
@require_POST
@roles_required("VOLUNTEER")
def update_assignment_status(request, pk, status):
    assignment = get_object_or_404(VolunteerAssignment, pk=pk, volunteer=request.user)
    allowed = {"PICKED_UP": ("ACCEPTED", "Resource pickup confirmed."),
               "CANCELLED": ("ACCEPTED", "Assignment released back to the volunteer board.")}
    if status not in allowed or assignment.status != allowed[status][0]:
        return HttpResponseBadRequest("Invalid assignment status transition.")
    assignment.status = status
    if status == "PICKED_UP":
        assignment.picked_up_at = timezone.now()
        assignment.save(update_fields=["status", "picked_up_at"])
    else:
        assignment.volunteer = None
        assignment.accepted_at = None
        assignment.status = "OPEN"
        assignment.save(update_fields=["status", "volunteer", "accepted_at"])
    messages.success(request, allowed[status][1])
    return redirect("dashboard")

@login_required
@roles_required("VOLUNTEER")
def submit_delivery_proof(request, pk):
    assignment = get_object_or_404(VolunteerAssignment, pk=pk, volunteer=request.user, status="PICKED_UP")
    if request.method == "POST":
        form = DeliveryProofForm(request.POST, request.FILES)
        if form.is_valid():
            with transaction.atomic():
                proof = form.save(commit=False)
                proof.assignment = assignment
                proof.save()
                assignment.status = "DELIVERED"
                assignment.delivered_at = timezone.now()
                assignment.save(update_fields=["status", "delivered_at"])
                assignment.donations.filter(donation_type="ITEM", status="PLEDGED").update(status="DELIVERED")
                notify(assignment.need.created_by, "Delivery completed", f"A volunteer submitted delivery proof for {assignment.need.title}.", "/dashboard/")
                donor_ids = assignment.donations.filter(donation_type="ITEM").values_list("donor_id", flat=True).distinct()
                for donor_user in get_user_model().objects.filter(pk__in=donor_ids):
                    notify(donor_user, "Your item donation was delivered", f"Your pledged item for {assignment.need.title} has been marked delivered.", "/dashboard/")
            messages.success(request, "Delivery proof submitted and the assigned item pledges were marked delivered.")
            return redirect("dashboard")
    else:
        form = DeliveryProofForm()
    return render(request, "core/form_page.html", {"form": form, "heading": "Confirm delivery",
        "intro": "Upload a delivery photo and a short note. Only assigned item donations will be marked delivered."})

def emergency(request):
    needs = NeedRequest.objects.filter(status="VERIFIED", is_emergency=True)
    return render(request, "core/emergency.html", {"needs": needs})


@login_required
def notification_list(request):
    items = request.user.notifications.all()[:100]
    return render(request, "core/notifications.html", {"notifications": items})

@login_required
@require_POST
def mark_notification_read(request, pk):
    item = get_object_or_404(Notification, pk=pk, user=request.user)
    item.is_read = True
    item.save(update_fields=["is_read"])
    return redirect(item.url or "notifications")

@login_required
def donation_receipt(request, pk):
    donation = get_object_or_404(Donation, pk=pk, donor=request.user, status="PAID", donation_type="MONEY")
    return render(request, "core/receipt.html", {"donation": donation})

@login_required
def impact_analytics(request):
    role = request.user.profile.role
    if role == "DONOR":
        qs = Donation.objects.filter(donor=request.user, status="PAID", donation_type="MONEY")
        context = {"title": "Your giving impact", "raised": qs.aggregate(v=Sum("amount"))["v"] or 0,
                   "payments": qs.count(), "needs_supported": qs.values("need_id").distinct().count(), "third_label": "Distinct needs supported", "show_fulfilled": False,
                   "recent": qs.select_related("need")[:20]}
    elif role in ("RECIPIENT", "ORGANIZATION"):
        needs = NeedRequest.objects.filter(created_by=request.user)
        donations = Donation.objects.filter(need__in=needs, status="PAID", donation_type="MONEY")
        context = {"title": "Request impact analytics", "raised": donations.aggregate(v=Sum("amount"))["v"] or 0,
                   "payments": donations.count(), "needs_supported": needs.count(), "third_label": "Your requests",
                   "fulfilled": needs.filter(status="FULFILLED").count(), "show_fulfilled": True, "recent": donations.select_related("need", "donor")[:20]}
    else:
        assignments = VolunteerAssignment.objects.filter(volunteer=request.user)
        context = {"title": "Your volunteer impact", "raised": Decimal("0.00"),
                   "payments": assignments.filter(status="DELIVERED").count(),
                   "needs_supported": assignments.values("need_id").distinct().count(), "third_label": "Needs served",
                   "fulfilled": assignments.filter(status="DELIVERED").count(), "show_fulfilled": True, "recent": []}
    return render(request, "core/analytics.html", context)


@login_required
def export_impact_csv(request):
    """Download a CSV limited to records the signed-in user is allowed to see."""
    role = request.user.profile.role
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="needmatch-impact.csv"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(["Date", "Request", "Contribution type", "Amount (BDT)", "Status", "District"])
    if role == "DONOR":
        rows = Donation.objects.filter(donor=request.user).select_related("need")
    elif role in ("RECIPIENT", "ORGANIZATION"):
        rows = Donation.objects.filter(need__created_by=request.user).select_related("need", "donor")
    else:
        rows = Donation.objects.filter(volunteer_assignments__volunteer=request.user).select_related("need").distinct()
    for item in rows.order_by("-created_at"):
        writer.writerow([item.created_at.strftime("%Y-%m-%d"), item.need.title, item.get_donation_type_display(), item.amount, item.get_status_display(), item.need.district])
    return response


def privacy_policy(request):
    return render(request, "core/policy.html", {"page_title": "Privacy policy", "policy_kind": "privacy"})


def terms_of_use(request):
    return render(request, "core/policy.html", {"page_title": "Terms of use", "policy_kind": "terms"})
