"""Local load test (docs/02 Phase 5): production-like process model without HTTPS.

PostgreSQL via DATABASE_URL, DEBUG off, gunicorn workers, throttles relaxed so
the test measures the application rather than the rate limiter. Never deploy.

``LOADTEST_LIKE_PRODUCTION=1`` keeps what production has instead: its password hashing, its
rate limits, a cache and queue shared by the workers (REDIS_URL) and one proxy in front, whose
X-Forwarded-For the k6 script writes (review L2-003).
"""

import dj_database_url

from .base import *  # noqa: F403
from .base import REST_FRAMEWORK
from .env import env, env_bool

SECRET_KEY = env("DJANGO_SECRET_KEY", "loadtest-only-secret-key-0123456789abcdef")
DEBUG = False
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]
DATABASES = {
    "default": dj_database_url.parse(env("DATABASE_URL", "postgres:///ecst_load"), conn_max_age=60)
}
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
if env_bool("LOADTEST_LIKE_PRODUCTION", False):
    _redis_url = env("REDIS_URL", required=True)
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": _redis_url,
        }
    }
    CELERY_BROKER_URL = _redis_url
    CELERY_TASK_ALWAYS_EAGER = False
    REST_FRAMEWORK = {**REST_FRAMEWORK, "NUM_PROXIES": 1}
    TRUSTED_PROXIES = 1
else:
    CELERY_TASK_ALWAYS_EAGER = True
    # Logins are not under test.
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    REST_FRAMEWORK = {
        **REST_FRAMEWORK,
        "DEFAULT_THROTTLE_RATES": {
            scope: "100000/minute" for scope in REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
        },
    }
LOGGING = {"version": 1, "disable_existing_loggers": False, "root": {"level": "WARNING"}}
