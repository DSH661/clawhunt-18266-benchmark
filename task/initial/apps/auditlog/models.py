from django.db import models
from django.utils import timezone


class AuditLog(models.Model):
    ts = models.DateTimeField(default=timezone.now)
    actor_id = models.BigIntegerField(null=True, blank=True)
    action = models.CharField(max_length=64)
    object_type = models.CharField(max_length=64, default="")
    object_id = models.CharField(max_length=64, default="")
    detail = models.TextField(default="{}")

    class Meta:
        db_table = "audit_log"
