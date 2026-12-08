from decimal import Decimal
from PIL import Image
from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Profile, NeedRequest, Donation, DeliveryProof

INPUT = "w-full rounded-xl border border-[#deded4] bg-white px-4 py-3 focus:outline-none focus:ring-2 focus:ring-[#f4b942]"

class StyledFormMixin:
    def style_fields(self):
        for field in self.fields.values():
            old = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = f"{old} {INPUT}".strip()

class SignupForm(StyledFormMixin, UserCreationForm):
    email = forms.EmailField(required=True)
    role = forms.ChoiceField(choices=Profile.ROLE_CHOICES)
    phone = forms.CharField(max_length=30, required=False)
    district = forms.CharField(max_length=100, required=False)
    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "role", "phone", "district", "password1", "password2")
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style_fields()
    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            user.email = self.cleaned_data["email"]
            user.first_name = self.cleaned_data.get("first_name", "")
            user.last_name = self.cleaned_data.get("last_name", "")
            user.save()
            profile, _ = Profile.objects.get_or_create(user=user)
            profile.role = self.cleaned_data["role"]
            profile.phone = self.cleaned_data.get("phone", "")
            profile.district = self.cleaned_data.get("district", "")
            profile.save()
        return user

class NeedRequestForm(StyledFormMixin, forms.ModelForm):
    money_goal = forms.DecimalField(min_value=Decimal("0.00"), max_value=Decimal("5000000.00"), max_digits=10, decimal_places=2, required=True, initial=Decimal("0.00"))
    class Meta:
        model = NeedRequest
        fields = ["title", "category", "description", "beneficiary_group", "district",
                  "upazila", "quantity_needed", "money_goal", "urgency", "is_emergency", "proof_document"]
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["beneficiary_group"].help_text = "Examples: orphan children, elderly people, persons with disabilities, homeless people, poor students, vulnerable families."
        self.fields["proof_document"].help_text = "Optional supporting document. Do not upload private identity documents unless requested by the review team. Maximum 5 MB."
        self.style_fields()

    def clean_proof_document(self):
        upload = self.cleaned_data.get("proof_document")
        if upload:
            if upload.size > 5 * 1024 * 1024:
                raise forms.ValidationError("The supporting document must be 5 MB or smaller.")
            content_type = getattr(upload, "content_type", "")
            if content_type not in ("application/pdf", "image/jpeg", "image/png"):
                raise forms.ValidationError("Upload a PDF, JPG or PNG supporting document.")
            if content_type == "application/pdf":
                header = upload.read(4)
                upload.seek(0)
                if header != b"%PDF":
                    raise forms.ValidationError("The uploaded PDF file could not be verified.")
            if content_type.startswith("image/"):
                try:
                    image = Image.open(upload)
                    image.verify()
                    upload.seek(0)
                except Exception:
                    raise forms.ValidationError("The uploaded image could not be read.")
        return upload

class MoneyDonationForm(StyledFormMixin, forms.ModelForm):
    amount = forms.DecimalField(min_value=Decimal("10.00"), max_value=Decimal("500000.00"), max_digits=10, decimal_places=2,
        widget=forms.NumberInput(attrs={"min": "10", "max": "500000", "step": "1", "placeholder": "e.g. 500"}))
    class Meta:
        model = Donation
        fields = ["amount"]
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style_fields()

class ItemDonationForm(StyledFormMixin, forms.ModelForm):
    item_description = forms.CharField(max_length=240, required=True, widget=forms.TextInput(attrs={"placeholder": "Describe the item and quantity you can provide"}))
    class Meta:
        model = Donation
        fields = ["item_description"]
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style_fields()

class DeliveryProofForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = DeliveryProof
        fields = ["image", "note"]
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["image"].help_text = "Upload a JPG, PNG or WebP image up to 5 MB. Avoid showing faces or sensitive personal information without consent."
        self.style_fields()
    def clean_image(self):
        image = self.cleaned_data.get("image")
        if image:
            if image.size > 5 * 1024 * 1024:
                raise forms.ValidationError("The delivery image must be 5 MB or smaller.")
            content_type = getattr(image, "content_type", "")
            if content_type not in ("image/jpeg", "image/png", "image/webp"):
                raise forms.ValidationError("Upload a JPG, PNG or WebP image.")
            try:
                opened = Image.open(image)
                opened.verify()
                image.seek(0)
            except Exception:
                raise forms.ValidationError("The uploaded image could not be read.")
        return image

class ProfilePreferencesForm(StyledFormMixin, forms.ModelForm):
    preferred_categories = forms.MultipleChoiceField(
        choices=NeedRequest.CATEGORIES, required=False,
        widget=forms.CheckboxSelectMultiple
    )
    class Meta:
        model = Profile
        fields = ["phone", "district", "organization_name", "preferred_categories"]
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style_fields()
