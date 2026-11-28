from django import forms
from django.core import validators
from django.db import models

from . import crypto


class EncryptedCharField(models.CharField):
    """У БД — лише шифротекст (AES-256-GCM); відкритий текст існує тільки в пам'яті.

    Колонка — TEXT, бо шифротекст довший за вихідне значення; max_length
    лишається для валідації форм. Пошук LIKE/exact по цих полях неможливий.
    """

    def get_internal_type(self):
        return "TextField"

    def from_db_value(self, value, expression, connection):
        return crypto.decrypt(value)

    def to_python(self, value):
        if value is None:
            return value
        return crypto.decrypt(value)

    def get_prep_value(self, value):
        if value is None:
            return None
        return crypto.encrypt(str(value))


class EncryptedEmailField(EncryptedCharField):
    default_validators = [validators.validate_email]

    def formfield(self, **kwargs):
        return super().formfield(**{"form_class": forms.EmailField, **kwargs})