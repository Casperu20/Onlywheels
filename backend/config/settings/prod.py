from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import env

DEBUG = False
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=False)

AUTH_COOKIE_SECURE = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"
# Needed when the SPA and the API run on different subdomains (e.g. ".onlywheels.tech").
CSRF_COOKIE_DOMAIN = env("CSRF_COOKIE_DOMAIN", default=None)

if PAYMENT_PROVIDER == "fake":  # noqa: F405
    raise ImproperlyConfigured("PAYMENT_PROVIDER=fake is not allowed in production.")
if SHIPPING_CARRIER == "demo":  # noqa: F405
    raise ImproperlyConfigured("SHIPPING_CARRIER=demo (simulated AWBs) is not allowed in production.")
if SMARTBILL_DEMO:  # noqa: F405
    if SMARTBILL_ENABLED:  # noqa: F405
        raise ImproperlyConfigured("SMARTBILL_DEMO=True requires SMARTBILL_ENABLED=False.")
    if PAYMENT_PROVIDER != "stripe" or not STRIPE_SECRET_KEY.startswith("sk_test_"):  # noqa: F405
        raise ImproperlyConfigured(
            "SMARTBILL_DEMO=True is only allowed with Stripe test-mode credentials in production."
        )

# Static files: compressed + hashed names, served by WhiteNoise (run `collectstatic` on deploy).
STORAGES = {
    **STORAGES,  # noqa: F405
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
