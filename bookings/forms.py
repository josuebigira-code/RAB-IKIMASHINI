from django import forms
from django.utils import timezone

from .models import Booking
from .services import BookingError, calculate_rental_cost

TEXT = {"class": "form-control"}
DATETIME_INPUT = {"class": "form-control", "type": "datetime-local"}


class BookingForm(forms.ModelForm):
    """Customer booking request form for one machine."""

    class Meta:
        model = Booking
        fields = ["rental_type", "start_date", "end_date", "note", "land_location", "land_latitude", "land_longitude", "land_area_ha"]
        widgets = {
            "rental_type": forms.Select({"class": "form-select"}),
            "start_date": forms.DateTimeInput(
                {**DATETIME_INPUT, "format": "%Y-%m-%dT%H:%M"}, format="%Y-%m-%dT%H:%M"
            ),
            "end_date": forms.DateTimeInput(
                {**DATETIME_INPUT, "format": "%Y-%m-%dT%H:%M"}, format="%Y-%m-%dT%H:%M"
            ),
            "note": forms.Textarea({**TEXT, "rows": 2}),
        }
        labels = {"start_date": "Start date and time", "end_date": "End date and time"}

    def __init__(self, *args, machinery=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.machinery = machinery
        self.fields["start_date"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"]
        self.fields["end_date"].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"]
        if machinery:
            now = timezone.localtime().strftime("%Y-%m-%dT%H:%M")
            self.fields["start_date"].widget.attrs.setdefault("min", now)
            self.fields["end_date"].widget.attrs.setdefault("min", now)
            self.fields["rental_type"].initial = Booking.RentalType.DAILY

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start_date"), cleaned.get("end_date")
        rental_type = cleaned.get("rental_type")
        if start and end:
            if end <= start:
                self.add_error("end_date", "The end date must be after the start date.")
            elif start < timezone.now() - timezone.timedelta(minutes=2):
                self.add_error("start_date", "The start date cannot be in the past.")
            elif self.machinery and rental_type:
                try:
                    days, total = calculate_rental_cost(self.machinery, rental_type, start, end, land_area_ha=cleaned.get("land_area_ha"))
                    self.estimated_days = days
                    self.estimated_total = total
                except BookingError as exc:
                    raise forms.ValidationError(str(exc))
        return cleaned
