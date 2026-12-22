from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.db import transaction

from .models import Customer, MachineryOwner, User, UserProfile
from .rwanda import DISTRICT_CHOICES, PROVINCE_CHOICES

# Common Bootstrap classes for widgets.
TEXT_INPUT = {"class": "form-control"}
SELECT_INPUT = {"class": "form-select"}


class RegistrationForm(UserCreationForm):
    """Public registration. Only customer and owner roles are allowed here."""

    ROLE_CHOICES = [
        (User.Role.CUSTOMER, "Customer / Farmer"),
        (User.Role.OWNER, "Machinery Owner"),
    ]

    role = forms.ChoiceField(choices=ROLE_CHOICES, widget=forms.RadioSelect, initial=User.Role.CUSTOMER)
    full_name = forms.CharField(max_length=150, label="Full name", widget=forms.TextInput(TEXT_INPUT))
    email = forms.EmailField(widget=forms.EmailInput(TEXT_INPUT))
    phone = forms.CharField(max_length=20, label="Phone number", widget=forms.TextInput(TEXT_INPUT))
    province = forms.ChoiceField(choices=[("", "Select province")] + list(PROVINCE_CHOICES), widget=forms.Select(SELECT_INPUT))
    district = forms.ChoiceField(choices=[("", "Select district")] + list(DISTRICT_CHOICES), widget=forms.Select(SELECT_INPUT))
    sector = forms.CharField(max_length=80, widget=forms.TextInput(TEXT_INPUT))
    cell = forms.CharField(max_length=80, widget=forms.TextInput(TEXT_INPUT))
    address = forms.CharField(max_length=255, required=False, widget=forms.TextInput(TEXT_INPUT))
    organization_name = forms.CharField(
        max_length=150,
        required=False,
        label="Organization / cooperative name",
        help_text="Optional. Only used for machinery owner accounts.",
        widget=forms.TextInput(TEXT_INPUT),
    )
    national_id = forms.CharField(
        max_length=30,
        required=False,
        label="National ID",
        help_text="Required for machinery owners. Kept private to RAB.",
        widget=forms.TextInput(TEXT_INPUT),
    )

    class Meta:
        model = User
        fields = ("username", "email", "phone")
        widgets = {
            "username": forms.TextInput(TEXT_INPUT),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].widget = forms.PasswordInput({"class": "form-control"})
        self.fields["password2"].widget = forms.PasswordInput({"class": "form-control"})

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email

    def clean_role(self):
        role = self.cleaned_data["role"]
        # Never allow public registration as RAB administrator.
        allowed = {User.Role.CUSTOMER, User.Role.OWNER}
        if role not in allowed:
            raise forms.ValidationError("You can only register as a customer or owner.")
        return role

    @transaction.atomic
    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = self.cleaned_data["role"]
        user.email = self.cleaned_data["email"]
        user.phone = self.cleaned_data["phone"]
        if commit:
            user.save()
            # The post_save signal created the records; now fill them in.
            profile = user.profile
            profile.full_name = self.cleaned_data["full_name"]
            profile.phone = self.cleaned_data["phone"]
            profile.province = self.cleaned_data["province"]
            profile.district = self.cleaned_data["district"]
            profile.sector = self.cleaned_data["sector"]
            profile.cell = self.cleaned_data["cell"]
            profile.address = self.cleaned_data["address"]
            profile.save()
            if user.role == User.Role.OWNER:
                owner = MachineryOwner.objects.get_or_create(user=user)[0]
                owner.organization_name = self.cleaned_data.get("organization_name", "")
                owner.national_id = self.cleaned_data.get("national_id", "")
                owner.save()
            elif user.role == User.Role.CUSTOMER:
                Customer.objects.get_or_create(user=user)
        return user


class ProfileForm(forms.ModelForm):
    """Edit the account and its profile."""

    full_name = forms.CharField(max_length=150, widget=forms.TextInput(TEXT_INPUT))
    email = forms.EmailField(widget=forms.EmailInput(TEXT_INPUT))
    phone = forms.CharField(max_length=20, required=False, widget=forms.TextInput(TEXT_INPUT))
    province = forms.ChoiceField(
        choices=[("", "Select province")] + list(PROVINCE_CHOICES),
        widget=forms.Select(SELECT_INPUT),
    )
    district = forms.ChoiceField(
        choices=[("", "Select district")] + list(DISTRICT_CHOICES),
        widget=forms.Select(SELECT_INPUT),
    )
    sector = forms.CharField(max_length=80, widget=forms.TextInput(TEXT_INPUT))
    cell = forms.CharField(max_length=80, widget=forms.TextInput(TEXT_INPUT))
    address = forms.CharField(max_length=255, required=False, widget=forms.TextInput(TEXT_INPUT))
    organization_name = forms.CharField(max_length=150, required=False, widget=forms.TextInput(TEXT_INPUT), label="Organization / cooperative name")
    national_id = forms.CharField(max_length=30, required=False, widget=forms.TextInput(TEXT_INPUT), label="National ID")

    class Meta:
        model = UserProfile
        fields = ()

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        if user:
            profile = user.profile
            self.fields["email"].initial = user.email
            for name in ("full_name", "phone", "province", "district", "sector", "cell", "address"):
                self.fields[name].initial = getattr(profile, name, "")
            if user.is_owner():
                self.fields["organization_name"].initial = user.owner_profile.organization_name
                self.fields["national_id"].initial = user.owner_profile.national_id
            else:
                self.fields.pop("organization_name")
                self.fields.pop("national_id")

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        qs = User.objects.filter(email__iexact=email).exclude(pk=self.user.pk)
        if qs.exists():
            raise forms.ValidationError("This email is used by another account.")
        return email

    @transaction.atomic
    def save(self, commit=True):
        profile = super().save(commit=False)
        profile.full_name = self.cleaned_data["full_name"]
        profile.phone = self.cleaned_data.get("phone", "")
        profile.province = self.cleaned_data["province"]
        profile.district = self.cleaned_data["district"]
        profile.sector = self.cleaned_data["sector"]
        profile.cell = self.cleaned_data["cell"]
        profile.address = self.cleaned_data.get("address", "")
        if commit:
            profile.save()
            user = self.user
            user.email = self.cleaned_data["email"]
            user.phone = profile.phone
            user.save(update_fields=["email", "phone"])
            if user.is_owner() and "organization_name" in self.cleaned_data:
                owner = user.owner_profile
                owner.organization_name = self.cleaned_data["organization_name"]
                if "national_id" in self.cleaned_data:
                    owner.national_id = self.cleaned_data["national_id"]
                owner.save(update_fields=["organization_name", "national_id"])
        return profile
