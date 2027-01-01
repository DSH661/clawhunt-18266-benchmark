from django.db import models
from django.utils import timezone


class Report(models.Model):
    reporter = models.ForeignKey("accounts.Member", on_delete=models.CASCADE, related_name="reports", db_column="reporter_id")
    target_kind = models.CharField(max_length=16)  # post|comment|member
    target_id = models.IntegerField()
    reason = models.CharField(max_length=500)
    status = models.CharField(max_length=16, default="pending")  # pending|upheld|dismissed|enforced
    decided_by = models.ForeignKey(
        "accounts.Member", on_delete=models.SET_NULL, null=True, blank=True, related_name="decided_reports", db_column="decided_by_id"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "reports_report"
        indexes = [
            models.Index(fields=["reporter", "-created_at"], name="ix_reports_reporter_created"),
            models.Index(fields=["status", "-created_at"], name="ix_reports_status_created"),
        ]


class ReportAttachment(models.Model):
    report = models.ForeignKey(Report, on_delete=models.CASCADE, related_name="attachments", db_column="report_id")
    file_uuid = models.CharField(max_length=64)
    original_name = models.CharField(max_length=255)
    size_bytes = models.IntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "reports_reportattachment"
        indexes = [
            models.Index(fields=["report"], name="ix_attachment_report"),
        ]
