import hashlib
from datetime import timezone

from django.db import migrations, models

CHAIN_GENESIS = "0" * 64

TRIGGER_SQL = """
CREATE OR REPLACE FUNCTION audit_log_immutable() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION USING ERRCODE = 'check_violation', MESSAGE = 'audit_log is append-only', DETAIL = TG_OP || ' blocked';
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_audit_log_immutable ON audit_log;
CREATE TRIGGER trg_audit_log_immutable
    BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION audit_log_immutable();
"""

TRIGGER_REVERSE_SQL = """
DROP TRIGGER IF EXISTS trg_audit_log_immutable ON audit_log;
DROP FUNCTION IF EXISTS audit_log_immutable();
"""


def backfill_chain(apps, schema_editor):
    """Hash-chain any rows that predate the chain columns (no-op on a fresh DB)."""
    AuditLog = apps.get_model("auditlog", "AuditLog")
    prev = CHAIN_GENESIS
    for row in AuditLog.objects.order_by("id"):
        ts = row.ts.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        actor = "-" if row.actor_id is None else str(row.actor_id)
        detail = row.detail or "{}"
        payload = "|".join([prev, ts, actor, row.action, row.object_type or "", row.object_id or "", detail])
        entry = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        row.prev_hash = prev
        row.entry_hash = entry
        row.save(update_fields=["prev_hash", "entry_hash"])
        prev = entry


class Migration(migrations.Migration):

    dependencies = [
        ("auditlog", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="auditlog",
            name="entry_hash",
            field=models.CharField(default="", max_length=64),
        ),
        migrations.AddField(
            model_name="auditlog",
            name="prev_hash",
            field=models.CharField(default="", max_length=64),
        ),
        migrations.AddIndex(
            model_name="auditlog",
            index=models.Index(fields=["action", "ts"], name="ix_audit_action_ts"),
        ),
        migrations.RunPython(backfill_chain, migrations.RunPython.noop),
        migrations.RunSQL(TRIGGER_SQL, TRIGGER_REVERSE_SQL),
    ]
