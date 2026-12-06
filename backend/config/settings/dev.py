from .base import *  # noqa: F403
from .base import env

DEBUG = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
AUTH_COOKIE_SECURE = False
SMARTBILL_DEMO = env.bool("SMARTBILL_DEMO", default=True)
