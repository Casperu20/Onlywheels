from django.conf import settings

from .base import CheckoutReturnUrls, CheckoutSession, PaymentProvider
from .fake import FakeProvider
from .netopia import NetopiaProvider
from .stripe_provider import StripeProvider

PROVIDERS: dict[str, type[PaymentProvider]] = {
    "fake": FakeProvider,
    "stripe": StripeProvider,
    "netopia": NetopiaProvider,
}


def get_provider() -> PaymentProvider:
    return PROVIDERS[settings.PAYMENT_PROVIDER]()


__all__ = ["CheckoutReturnUrls", "CheckoutSession", "PaymentProvider", "get_provider"]
