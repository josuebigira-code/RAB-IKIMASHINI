from django import forms

from machinery.models import Machinery

from .models import MaintenanceRecord

TEXT = {"class": "form-control"}
SELECT = {"class": "form-select"}


class MaintenanceReportForm(forms.ModelForm):
    class Meta:
        model = MaintenanceRecord
        fields = ["machinery", "title", "description"]
        widgets = {
            "machinery": forms.Select(SELECT),
            "title": forms.TextInput(TEXT),
            "description": forms.Textarea({**TEXT, "rows": 3}),
        }
        labels = {"title": "Problem summary"}

    def __init__(self, *args, owner=None, **kwargs):
        super().__init__(*args, **kwargs)
        if owner is not None:
            self.fields["machinery"].queryset = owner.machinery.all()
        else:
            self.fields["machinery"].queryset = Machinery.objects.none()


class MaintenanceUpdateForm(forms.Form):
    status = forms.ChoiceField(
        choices=[
            (MaintenanceRecord.Status.UNDER_REPAIR, "Under repair"),
            (MaintenanceRecord.Status.RESOLVED, "Resolved"),
        ],
        widget=forms.Select(SELECT),
    )
    resolution_notes = forms.CharField(
        required=False, widget=forms.Textarea({**TEXT, "rows": 2}),
        label="Notes (repair activity or resolution)",
    )
