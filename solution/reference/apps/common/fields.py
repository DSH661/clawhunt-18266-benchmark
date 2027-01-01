"""Model field that encrypts PII at rest (hardened reference)."""
from django.db import models

from apps.common.crypto import decrypt_field, encrypt_field


class EncryptedCharField(models.CharField):
    """CharField storing an authenticated ciphertext (v1:...) in the database.

    Python-side attribute values stay readable; values written through the ORM
    (save/bulk_create/update) are encrypted, and values loaded from the database
    are decrypted transparently. Legacy plaintext rows (without the v1: prefix)
    are returned as-is until the data migration re-encrypts them.
    """

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if value is None or value == "":
            return value
        return encrypt_field(str(value))

    def from_db_value(self, value, expression, connection):
        if value is None:
            return value
        return decrypt_field(value)

    def to_python(self, value):
        if value is None:
            return value
        return str(value)
