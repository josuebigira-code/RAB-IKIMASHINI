from decimal import Decimal

from django import forms

from machinery.models import Machinery

from .services import validate_coordinates

TEXT = {"class": "form-control"}


class ManualLocationForm(forms.Form):
    """Owner manual position update for one of their machines."""

    machinery = forms.ModelChoiceField(queryset=Machinery.objects.none(), widget=forms.Select({"class": "form-select"}))
    latitude = forms.DecimalField(min_value=-90, max_value=90, max_digits=9, decimal_places=6, widget=forms.NumberInput({**TEXT, "step": "any"}))
    longitude = forms.DecimalField(min_value=-180, max_value=180, max_digits=9, decimal_places=6, widget=forms.NumberInput({**TEXT, "step": "any"}))

    def __init__(self, *args, owner=None, **kwargs):
        super().__init__(*args, **kwargs)
        if owner is not None:
            self.fields["machinery"].queryset = owner.machinery.all()

    def clean(self):
        cleaned = super().clean()
        lat, lng = cleaned.get("latitude"), cleaned.get("longitude")
        if lat is not None and lng is not None:
            try:
                validate_coordinates(lat, lng)
            except ValueError as exc:
                raise forms.ValidationError(str(exc))
        return cleaned
