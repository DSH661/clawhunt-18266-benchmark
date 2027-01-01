from django.db import models
from django.utils import timezone


class DirectMessage(models.Model):
    sender = models.ForeignKey("accounts.Member", on_delete=models.CASCADE, related_name="sent_messages", db_column="sender_id")
    recipient = models.ForeignKey("accounts.Member", on_delete=models.CASCADE, related_name="received_messages", db_column="recipient_id")
    body = models.CharField(max_length=2000)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "messages_directmessage"
        indexes = [
            models.Index(fields=["sender", "-created_at"], name="ix_dm_sender_created"),
            models.Index(fields=["recipient", "read_at"], name="ix_dm_recipient_read"),
        ]
