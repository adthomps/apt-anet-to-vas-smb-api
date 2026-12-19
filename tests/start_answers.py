"""Complete start answers for coding-start tests. Claims are user claims, not code signals."""

from __future__ import annotations

SIM_START = {
    "product": "SIM",
    "q_intent": "take a payment",
    "q_card_entry": "on an Authorize.Net page",
    "q_product_names": "SIM",
    "q_plugin_or_custom": "custom code",
    "q_saved_cards": "no",
    "environment": "sandbox",
    "language": "python",
    "jwt_form": "shared_secret",
    "country": "US",
    "locale": "en_US",
    "origin": "https://checkout.example",
    "receipt_url": "https://checkout.example/receipt",
    "cancel_url": "https://checkout.example/cancel",
    "checkout_layout": "embedded",
    "add_payment_types": "no",
    "save_credentials": "no",
    "payer_auth": "no",
    "fulfillment_needs_webhook": "wait",
    "send_receipt_email": "no",
    "currency": "USD",
    "amount": "1.00",
    "partner_integration": "no",
    "secret_store": "env",
}

AIM_START = {
    "product": "AIM",
    "q_intent": "take a payment",
    "q_card_entry": "on your server",
    "q_product_names": "AIM",
    "q_plugin_or_custom": "custom code",
    "q_saved_cards": "no",
    "environment": "sandbox",
    "language": "python",
    "jwt_form": "shared_secret",
    "capture": "sale",
    "bill_to": "no",
    "follow_on": "none",
    "amount": "4.50",
    "currency": "USD",
    "partner_integration": "no",
    "secret_store": "env",
}

LINK_START = {
    **SIM_START,
    "product": "Simple Checkout",
    "q_product_names": "Simple Checkout",
    "q_card_entry": "payment button or link",
    "link_shape": "button",
    "amount_mode": "fixed",
}
