from django import forms

from .models import Room


class RoomForm(forms.ModelForm):
    class Meta:
        model = Room
        fields = ["name", "room_type", "description", "capacity", "price_per_hour", "features", "image", "is_active"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "room_type": forms.Select(attrs={"class": "form-select"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
            "capacity": forms.NumberInput(attrs={"class": "form-control", "min": 1}),
            "price_per_hour": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": 0}),
            "features": forms.CheckboxSelectMultiple(),
            "image": forms.ClearableFileInput(attrs={"class": "form-control", "accept": "image/png,image/jpeg,image/webp"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }
