"""Remember the embedding of a question, so we do not ask Jina twice."""

import hashlib
import json

import redis

from contextgate.cache.redis_client import get_redis
from contextgate.embeddings.jina import embed_query, settings

CACHE_SECONDS = 24 * 60 * 60  # keep for one day


def cache_key(text):
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return "embedding:" + settings.embedding_model + ":" + str(settings.embedding_dim) + ":" + digest


def embed_query_cached(text):
    key = cache_key(text)

    try:
        cached = get_redis().get(key)
        if cached is not None:
            return json.loads(cached)
    except redis.RedisError:
        pass  # the cache is optional: if Redis is down we just ask Jina

    vector = embed_query(text)

    try:
        get_redis().setex(key, CACHE_SECONDS, json.dumps(vector))
    except redis.RedisError:
        pass
    return vector