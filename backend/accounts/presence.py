import time
import uuid
from chat.rate_limit import redis_client

# A connection must send a heartbeat every 15  seconds

HEARTBEAT_INTERVAL = 15

# A connection expires after 45 seconds without a heartbeat.

CONNECTION_TTL = 45

def connection_key(user_id):
    """
    Redis sorted set containing all active connections
    belonging to one user.
    """

    return f"presence:user:{user_id}:connections"

# Remove expired connections and register a new connection.
# Returns the number of connections that existed before
# registering this connection

REGISTER_CONNECTION_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local expiry = tonumber(ARGV[2])
local connection_id = ARGV[3]

redis.call(
"ZREMRANGEBYSCORE",
key,
"-inf",
now
)

local previous_count = redis.call("ZCARD", key)

redis.call(
    "ZADD",
    key,
    expiry,
    connection_id
)


return previous_count
"""

# Renew an existing connection's expirery.
# If its previous entry expired. it is registered again.
# Returns the number of connections before renewal.

HEARTBEAT_SCRIPT = REGISTER_CONNECTION_SCRIPT

# Remove a connection and clean up expired connections

# Returns:
#   {previous_count, remaining_count}

REMOVE_CONNECTION_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local connection_id = ARGV[2]

redis.call(
"ZREMRANGEBYSCORE",
key,
"-inf",
now
)

local previous_count = redis.call("ZCARD", key)

redis.call(
"ZREM",
key,
connection_id
)

local remaining_count = redis.call("ZCARD", key)

if remaining_count == 0 then 
    redis.call("DEL", key)
end

return {
previous_count,
remaining_count
}
"""

CLEANUP_EXPIRED_CONNECTIONS_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])

local previous_count = redis.call("ZCARD", key)

redis.call(
"ZREMRANGEBYSCORE",
key,
"-inf",
now
)

local remaining_count = redis.call("ZCARD", key)

if remaining_count == 0 then
    redis.call("DEL", key)
end

return {
previous_count,
remaining_count
}
"""

def register_connection(user_id):
    """
    Register a unique browser-tab/devise connection.

    Returns:
        connection_id: Unique identifier.
        become_online: True if this was the user's first connection.
    """

    connection_id = uuid.uuid4().hex

    now_ms = int(time.time() * 1000)
    expiry_ms = now_ms + CONNECTION_TTL * 1000

    previous_count = redis_client.eval(
        REGISTER_CONNECTION_SCRIPT,
        1,
        connection_key(user_id),
        now_ms,
        expiry_ms,
        connection_id,
    )

    return connection_id, previous_count == 0

def refresh_connection(user_id, connection_id):
    """
    Renew the connection's expiry after a heartbeat.

    Returns True if the user had no other active connection
    and this connection restored their online status.
    """

    now_ms = int(time.time() * 1000)
    expiry_ms = now_ms + CONNECTION_TTL * 1000

    previous_count = redis_client.eval(
        HEARTBEAT_SCRIPT,
        1,
        connection_key(user_id),
        now_ms,
        expiry_ms,
        connection_id,
    )

    return previous_count == 0

def remove_connection(user_id, connection_id):

    now_ms = int(time.time() * 1000)

    result = redis_client.eval(
        REMOVE_CONNECTION_SCRIPT,
        1,
        connection_key(user_id),
        now_ms,
        connection_id,
    )

    previous_count = int(result[0])

    remaining_count = int(result[1])

    # Only report an offline transition if an existing
    # connection was removed and tho connections remain.

    return previous_count > 0 and remaining_count == 0


def cleanup_expired_connections(user_id):
    """
    Remove expired connections for a user.
    Returns True only when the user had connections
    but none remain after expired connections are removed.
    """

    now_ms = int(time.time() * 1000)

    result = redis_client.eval(
        CLEANUP_EXPIRED_CONNECTIONS_SCRIPT,
        1,
        connection_key(user_id),
        now_ms,
    )

    previous_count = int(result[0])
    remaining_count = int(result[1])

    return previous_count > 0 and remaining_count == 0