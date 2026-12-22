import base64
import hashlib
import json
import os
import time
import uuid

import jwt
import requests

BASE = os.environ["VAS_SMB_RUN_ENVIRONMENT"]  # https://apitest.visaacceptance.com


def _headers(method, path, body):
    digest = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
    now = int(time.time())
    tok = jwt.encode(
        {
            "iss": os.environ["VAS_SMB_MERCHANT_ID"],
            "iat": now,
            "exp": now + 120,
            "jti": str(uuid.uuid4()),
            "request-method": method,
            "request-resource-path": path,
            "v-c-jwt-version": "2",
            "digest": digest,
            "digestAlgorithm": "SHA-256",
        },
        base64.b64decode(os.environ["VAS_SMB_SECRET_KEY"]),
        algorithm="HS256",
        headers={"kid": os.environ["VAS_SMB_API_KEY_ID"]},
    )
    return {"content-type": "application/json", "Authorization": f"Bearer {tok}"}


def create_session(amount, currency="USD"):
    # MLE shapes: encryptedRequest and encryptedResponse. RSA-OAEP-256. Do not copy crypto samples.
    body = json.dumps(
        {
            "targetOrigins": ["https://shop.example.com"],
            "allowedCardNetworks": ["VISA", "MASTERCARD"],
            "allowedPaymentTypes": ["PANENTRY"],
            "country": "US",
            "locale": "en_US",
            "data": {"orderInformation": {"amountDetails": {"totalAmount": amount, "currency": currency}}},
            "completeMandate": {"type": "AUTH"},
        }
    )
    r = requests.post(BASE + "/uc/v1/sessions", data=body, headers=_headers("post", "/uc/v1/sessions", body), timeout=30)
    return r.text


def authorize(transient_token, amount, currency="USD"):
    path = "/pts/v2/payments"
    body = json.dumps(
        {
            "processingInformation": {"capture": False},
            "tokenInformation": {"transientTokenJwt": transient_token},
            "orderInformation": {"amountDetails": {"totalAmount": amount, "currency": currency}},
        }
    )
    r = requests.post(BASE + path, data=body, headers=_headers("post", path, body), timeout=30)
    return r.json().get("id")


def capture(payment_id, amount):
    path = f"/pts/v2/payments/{payment_id}/captures"
    body = json.dumps({"orderInformation": {"amountDetails": {"totalAmount": amount, "currency": "USD"}}})
    return requests.post(BASE + path, data=body, headers=_headers("post", path, body), timeout=30).status_code == 201


def create_subscription(customer_id):
    path = "/rbs/v1/subscriptions"
    body = json.dumps({"paymentInformation": {"customer": {"id": customer_id}}})
    r = requests.post(BASE + path, data=body, headers=_headers("post", path, body), timeout=30)
    return r.json().get("id")


def subscribe_webhooks(webhook_url):
    path = "/notification-subscriptions/v2/webhooks"
    body = json.dumps({"webhookUrl": webhook_url})
    r = requests.post(BASE + path, data=body, headers=_headers("post", path, body), timeout=30)
    return r.status_code
