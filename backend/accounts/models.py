from django.db import models
from django.conf import settings

# Create your models here.

class UserPresence(models.Model):
    class Visibility(models.TextChoices):
        EVERYONE = "EVERYONE", "Everyone"
        CONVERSATIONS = "CONVERSATIONS", "Conversatio participants"
        NOBODY = "NOBODY", "Nobody"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="presence"
    )
    # Last time the user was confirmed offline.
    last_seen = models.DateTimeField(
        null=True,
        blank=True,
    )
    # Who can see wheather this user is online.
    online_visibility = models.CharField(
        max_length=20,
        choices=Visibility.choices,
        default=Visibility.CONVERSATIONS,
    )

    # who can see this users last-seen timestamp.

    last_seen_visibility = models.CharField(
        max_length=20,
        choices=Visibility.choices,
        default = Visibility.CONVERSATIONS
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    def __str__(self):
        return f"Presence: {self.user}"

class UserBlock(models.Model):
    # The user who initiates the block.

    blocker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="blocks_created"
    )

    # The user being blocked.

    blocked = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="blocks_received",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            # A user cannot block the same person twice

            models.UniqueConstraint(
                fields=["blocker", "blocked"],
                name="unque_user_block",
            ),

            # A user cannot block themselves.

            models.CheckConstraint(
                condition=~models.Q(
                    blocker=models.F("blocked")
                ),

                name = "prevent_self_block",
            ),
        ]

        indexes = [
            models.Index(
                fields=["blocked", "blocker"],
                name="block_reverse_lookup",
            ),
        ]

    def __str__(self):
        return f"{self.blocker} blocked {self.blocked}"
