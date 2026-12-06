from django.urls import path

from .views import FakePaymentCompleteView, NetopiaWebhookView, StripeWebhookView, stripe_checkout_return

urlpatterns = [
    path(
        "stripe/return/<slug:order_number>/<str:result>/",
        stripe_checkout_return,
        name="stripe-checkout-return",
    ),
    path("webhook/stripe/", StripeWebhookView.as_view(), name="stripe-webhook"),
    path("webhook/netopia/", NetopiaWebhookView.as_view(), name="netopia-webhook"),
    path("fake/complete/", FakePaymentCompleteView.as_view(), name="fake-payment-complete"),
]
