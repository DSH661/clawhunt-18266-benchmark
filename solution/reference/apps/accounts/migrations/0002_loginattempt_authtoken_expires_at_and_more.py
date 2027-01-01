import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models

import apps.common.fields


def encrypt_existing(apps, schema_editor):
    """Re-encrypt legacy plaintext PII and hash legacy plaintext bearer tokens (no-op on a fresh DB)."""
    from apps.common.crypto import encrypt_field, hash_token

    with schema_editor.connection.cursor() as cur:
        cur.execute("SELECT id, phone, id_number FROM accounts_member")
        for rid, phone, idn in cur.fetchall():
            updates = {}
            for col, val in (("phone", phone), ("id_number", idn)):
                if val and not str(val).startswith("v1:"):
                    updates[col] = encrypt_field(val)
            if updates:
                sets = ", ".join("{} = %s".format(c) for c in updates)
                cur.execute("UPDATE accounts_member SET " + sets + " WHERE id = %s", list(updates.values()) + [rid])
        cur.execute("SELECT id, token, created_at FROM accounts_authtoken")
        for tid, tok, created in cur.fetchall():
            if tok and len(str(tok)) != 64:
                cur.execute(
                    "UPDATE accounts_authtoken SET token = %s, expires_at = COALESCE(expires_at, created_at + interval '1 hour'), "
                    "revoked_at = COALESCE(revoked_at, now()) WHERE id = %s",
                    [hash_token(tok), tid],
                )


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="LoginAttempt",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("email", models.CharField(max_length=190)),
                ("ip", models.CharField(max_length=64)),
                ("failed_count", models.IntegerField(default=0)),
                ("locked_until", models.DateTimeField(blank=True, null=True)),
                ("last_failed_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "db_table": "accounts_loginattempt",
            },
        ),
        migrations.AddField(
            model_name="authtoken",
            name="expires_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="authtoken",
            name="revoked_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="member",
            name="id_number",
            field=apps.common.fields.EncryptedCharField(max_length=512),
        ),
        migrations.AlterField(
            model_name="member",
            name="phone",
            field=apps.common.fields.EncryptedCharField(max_length=512),
        ),
        migrations.AddIndex(
            model_name="authtoken",
            index=models.Index(fields=["token"], name="ix_auth_token_digest"),
        ),
        migrations.AddIndex(
            model_name="authtoken",
            index=models.Index(fields=["member", "revoked_at", "expires_at"], name="ix_auth_token_member"),
        ),
        migrations.AddConstraint(
            model_name="loginattempt",
            constraint=models.UniqueConstraint(fields=("email", "ip"), name="uq_loginattempt_email_ip"),
        ),
        migrations.RunPython(encrypt_existing, migrations.RunPython.noop),
    ]
