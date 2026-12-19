import re
from .models import MessageMention

MENTION_PATTERN = re.compile(
    r"(?<![\w@])@([\w.@+-]{1,150})",
    re.UNICODE
)

def sync_message_mentions(message):
    """
    Synchronize the mentions attached to a message.

    Only members of group can be mentioned.

    The message sender cannot mention themselves.
    """

    # Private conversations do not support mentions.

    if not message.conversation.is_group:
        message.mentions.all().delete()

        return []

    # Extract unique usernames from the message.

    usernames = {
        match.casefold()
        for match in MENTION_PATTERN.findall(message.content)
    }

    if not usernames:
        message.mentions.all().delete()
        return []

    # Only resolve usernames belonging to this conversation.

    participants = message.conversation.participants.exclude(
        id=message.sender_id
    ).only(
        "id",
        "username",
        "first_name",
        "last_name"
    )

    mentioned_users = [
        user
        for user in participants
        if user.username.casefold() in usernames
    ]

    # Remove previous mentions so edits can update them too

    message.mentions.all().delete()

    mention_records = [
        MessageMention(
            message=message,
            user=user
        )
        for user in mentioned_users
    ]

    if mention_records:
        MessageMention.objects.bulk_create(mention_records)

    return [
        {
            "id": user.id,
            "username": user.username,
            "display_name": (
                user.get_full_name().strip() or
                user.username
            )
        }
        for user in mentioned_users
    ]