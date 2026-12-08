"""Limit how many requests one user can make per minute."""

import time

from contextgate.cache.redis_client import get_redis
from contextgate.core.errors import AppError

LIMIT_PER_MINUTE = 30


class RateLimitError(AppError):
    """The user made too many requests."""

    status_code = 429
    code = "rate_limited"
    default_message = "Too many requests. Please wait a minute."


def check_rate_limit(tenant_id, user_id, limit=LIMIT_PER_MINUTE, window_seconds=60):
    """Count the requests in the current minute. Raises RateLimitError above the limit."""
    window = int(time.time() // window_seconds)
    key = "ratelimit:" + str(tenant_id) + ":" + str(user_id) + ":" + str(window)

    client = get_redis()
    count = client.incr(key)
    if count == 1:
        client.expire(key, window_seconds + 5)  # the counter cleans itself up
    if count > limit:
        raise RateLimitError()