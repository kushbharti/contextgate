import redis

from contextgate.core.config import get_settings


def get_redis():
    """A Redis connection. It uses the same settings as Celery."""
    return redis.Redis.from_url(get_settings().redis_url)