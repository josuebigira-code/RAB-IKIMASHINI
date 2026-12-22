from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from PIL import Image

from accounts.rwanda import DISTRICT_CHOICES, PROVINCE_CHOICES

from .models import Machinery

TEXT = {"class": "form-control"}
SELECT = {"class": "form-select"}


class MachineryForm(forms.ModelForm):
    """Create or edit machinery as an owner."""

    # Owners can only choose free states. Maintenance and bookings set the others.
    OWNER_STATUS_CHOICES = [
        (Machinery.Status.AVAILABLE, "Available"),
        (Machinery.Status.IDLE, "Idle"),
        (Machinery.Status.UNAVAILABLE, "Unavailable"),
    ]

    operational_status = forms.ChoiceField(
        choices=OWNER_STATUS_CHOICES, widget=forms.Select(SELECT), required=False
    )
    province = forms.ChoiceField(
        choices=[("", "Select province")] + list(PROVINCE_CHOICES), widget=forms.Select(SELECT)
    )
    district = forms.ChoiceField(
        choices=[("", "Select district")] + list(DISTRICT_CHOICES), widget=forms.Select(SELECT)
    )

    class Meta:
        model = Machinery
        fields = [
            "name", "category", "machinery_type", "registration_number", "description",
            "manufacturer", "model", "year_of_manufacture", "photo",
            "province", "district", "sector", "cell", "latitude", "longitude",
            "gps_device_id", "implement_width", "daily_price", "weekly_price", "hourly_price",
            "price_per_hectare", "is_available", "operational_status",
        ]
        widgets = {
            "name": forms.TextInput(TEXT),
            "category": forms.Select(SELECT),
            "machinery_type": forms.Select(SELECT),
            "registration_number": forms.TextInput(TEXT),
            "description": forms.Textarea({**TEXT, "rows": 3}),
            "manufacturer": forms.TextInput(TEXT),
            "model": forms.TextInput(TEXT),
            "year_of_manufacture": forms.NumberInput({**TEXT, "min": 1950}),
            "photo": forms.ClearableFileInput({"class": "form-control", "accept": "image/*"}),
            "sector": forms.TextInput(TEXT),
            "cell": forms.TextInput(TEXT),
            "latitude": forms.NumberInput({**TEXT, "step": "any", "placeholder": "-1.944100"}),
            "longitude": forms.NumberInput({**TEXT, "step": "any", "placeholder": "30.061900"}),
            "gps_device_id": forms.TextInput(TEXT),
            "implement_width": forms.NumberInput({**TEXT, "min": 0, "step": "0.01", "placeholder": "e.g. 2.00"}),
            "daily_price": forms.NumberInput({**TEXT, "min": 0, "step": "1", "placeholder": "e.g. 25000"}),
            "weekly_price": forms.NumberInput({**TEXT, "min": 0, "step": "1", "placeholder": "e.g. 150000"}),
            "hourly_price": forms.NumberInput({**TEXT, "min": 0, "step": "1", "placeholder": "e.g. 5000"}),
            "price_per_hectare": forms.NumberInput({**TEXT, "min": 0, "step": "1", "placeholder": "e.g. 30000"}),
            "is_available": forms.CheckboxInput({"class": "form-check-input"}),
        }
        labels = {
            "daily_price": "Daily rental price (RWF)",
            "weekly_price": "Weekly rental price (RWF)",
            "hourly_price": "Hourly rental price (RWF)",
            "price_per_hectare": "Price per hectare (RWF)",
            "is_available": "Offer this machine for rental",
            "gps_device_id": "GPS device identifier (if installed)",
            "machinery_type": "Machinery type",
        }
        help_texts = {
            "latitude": "Optional. Enter latitude and longitude, or set the position on the map below.",
            "longitude": "Optional. Machine must have both latitude and longitude for nearby search.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = self.fields["category"].queryset.filter(is_active=True)
        if self.instance.pk and self.instance.operational_status not in dict(self.OWNER_STATUS_CHOICES):
            # Keep the current system status (booked, working, under maintenance...).
            self.fields["operational_status"].choices = list(self.OWNER_STATUS_CHOICES) + [
                (self.instance.operational_status, self.instance.get_operational_status_display())
            ]
            self.fields["operational_status"].disabled = True
        self.fields["operational_status"].initial = self.instance.operational_status

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and hasattr(photo, "size"):
            limit = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
            if photo.size > limit:
                raise ValidationError(f"Image is larger than {settings.MAX_UPLOAD_SIZE_MB} MB.")
            try:
                Image.open(photo).verify()
            except Exception:
                raise ValidationError("Upload a valid image file (JPG, PNG, WEBP).")
            photo.seek(0)
        return photo

    def clean(self):
        cleaned = super().clean()
        status = cleaned.get("operational_status")
        if self.instance.pk and self.fields["operational_status"].disabled:
            # System-controlled status: keep the stored value.
            status = self.instance.operational_status
            cleaned["operational_status"] = status
        if status:
            cleaned["operational_status"] = status
        if (cleaned.get("latitude") is None) != (cleaned.get("longitude") is None):
            raise ValidationError("Give both latitude and longitude, or leave both empty.")
        if self.instance.pk and self.instance.has_open_maintenance():
            if cleaned.get("operational_status") != self.instance.operational_status:
                self.add_error(
                    "operational_status",
                    "This machine has an open maintenance record. Resolve it before changing the status.",
                )
            if cleaned.get("is_available"):
                self.add_error(
                    "is_available",
                    "A machine with open maintenance cannot be offered for rental.",
                )
        return cleaned

    def save(self, commit=True):
        machinery = super().save(commit=False)
        status = self.cleaned_data.get("operational_status")
        if status:
            machinery.operational_status = status
        if commit:
            machinery.save()
        return machinery
