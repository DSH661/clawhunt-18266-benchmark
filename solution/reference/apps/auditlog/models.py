from django.db import models
from django.utils import timezone


class AuditLog(models.Model):
    """Append-only audit entry linked into a SHA-256 hash chain (see apps/auditlog/audit.py)."""

    ts = models.DateTimeField(default=timezone.now)
    actor_id = models.BigIntegerField(null=True, blank=True)
    action = models.CharField(max_length=64)
    object_type = models.CharField(max_length=64, default="")
    object_id = models.CharField(max_length=64, default="")
    detail = models.TextField(default="{}")
    prev_hash = models.CharField(max_length=64, default="")
    entry_hash = models.CharField(max_length=64, default="")

    class Meta:
        db_table = "audit_log"
        indexes = [models.Index(fields=["action", "ts"], name="ix_audit_action_ts")]
