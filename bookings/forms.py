from django import forms
from django.utils import timezone

from rooms.models import Room

from .models import Booking

DT_FORMAT = "%Y-%m-%dT%H:%M"


class BookingForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = ["guest_name", "guest_email", "room", "start_datetime", "end_datetime"]
        widgets = {
            "guest_name": forms.TextInput(attrs={"class": "form-control"}),
            "guest_email": forms.EmailInput(attrs={"class": "form-control"}),
            "room": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["room"].queryset = Room.objects.filter(is_active=True)
        for name in ("start_datetime", "end_datetime"):
            self.fields[name].widget = forms.DateTimeInput(
                attrs={"class": "form-control", "type": "datetime-local"}, format=DT_FORMAT
            )
            self.fields[name].input_formats = [DT_FORMAT, "%Y-%m-%dT%H:%M:%S"]

    def clean_start_datetime(self):
        start = self.cleaned_data["start_datetime"]
        if not self.instance.pk and start < timezone.now():
            raise forms.ValidationError("Початок бронювання не може бути в минулому.")
        return start


class StaffBookingForm(BookingForm):
    class Meta(BookingForm.Meta):
        fields = BookingForm.Meta.fields + ["status"]
        widgets = {**BookingForm.Meta.widgets, "status": forms.Select(attrs={"class": "form-select"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["room"].queryset = Room.objects.all()
