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