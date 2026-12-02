import math
import time
import uuid

import redis
from redis.exceptions import RedisError
from asgiref.sync import sync_to_async


from django.conf import settings


# Redis client is created once and reused.
# The connection is established lazily when first used.
redis_client = redis.Redis.from_url(
    settings.REDIS_URL,
    decode_responses=True
)


MESSAGE_RATE_LIMIT = settings.WS_MESSAGE_RATE_LIMIT
MESSAGE_RATE_WINDOW = settings.WS_MESSAGE_RATE_WINDOW


class RateLimitBackendUnavailable(Exception):
    """Raised when Redis cannot perform a rate-limit check."""


# Atomic sliding-window rate limiter.
#
# KEYS[1] = user-specific Redis key
#
# ARGV[1] = current timestamp in milliseconds
# ARGV[2] = window duration in milliseconds
# ARGV[3] = maximum allowed messages
# ARGV[4] = unique message-attempt identifier
#
# Returns:
#   {1, remaining_count} when allowed
#   {0, retry_after_ms} when rate limited
#
RATE_LIMIT_SCRIPT = """
local key = KEYS[1]

local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]

local cutoff = now - window

-- Remove events outside the sliding window.
redis.call(
    "ZREMRANGEBYSCORE",
    key,
    "-inf",
    cutoff
)

local count = redis.call("ZCARD", key)

if count >= limit then
    local oldest = redis.call(
        "ZRANGE",
        key,
        0,
        0,
        "WITHSCORES"
    )

    local retry_after = 0

    if oldest[2] then
        retry_after = tonumber(oldest[2]) + window - now
    end

    return {0, retry_after}
end

-- Record this accepted message attempt.
redis.call(
    "ZADD",
    key,
    now,
    member
)

-- Expire the key shortly after the window ends.
redis.call(
    "PEXPIRE",
    key,
    window + 1000
)

return {1, count + 1}
"""


async def check_message_rate_limit(user_id):
    """
    Check whether this user may send another WebSocket message.

    Returns:
        (True, 0) if allowed
        (False, retry_after_seconds) if rate limited

    Raises:
        RateLimitBackendUnavailable if Redis is unavailable.
    """

    now_ms = int(time.time() * 1000)

    window_ms = MESSAGE_RATE_WINDOW * 1000

    redis_key = f"ws:message-rate:user:{user_id}"

    # Unique member prevents two messages sent in the same 
    # millisecond from overwriting each other.

    member = uuid.uuid4().hex

    try:
        result = await sync_to_async(
            redis_client.eval,
            thread_sensitive=False
        )(
            RATE_LIMIT_SCRIPT,
            1,
            redis_key,
            now_ms,
            window_ms,
            MESSAGE_RATE_LIMIT,
            member
        )

    except RedisError as exc:
        raise RateLimitBackendUnavailable from exc

    allowed = bool(result[0])

    if allowed:
        return True, 0

    retry_after_ms = max(0, int(result[1]))

    retry_after_seconds = max(
        1,
        math.ceil(retry_after_ms / 1000),
    )

    return False, retry_after_seconds