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
    tok = jwt.encode({"iss": os.environ["VAS_SMB_MERCHANT_ID"], "iat": now, "exp": now + 120, "jti": str(uuid.uuid4()),
                      "request-method": method, "request-resource-path": path, "v-c-jwt-version": "2",
                      "digest": digest, "digestAlgorithm": "SHA-256"},
                     base64.b64decode(os.environ["VAS_SMB_SECRET_KEY"]), algorithm="HS256",
                     headers={"kid": os.environ["VAS_SMB_API_KEY_ID"]})
    return {"content-type": "application/json", "Authorization": f"Bearer {tok}"}

def create_session(amount, currency="USD"):
    body = json.dumps({"targetOrigins": ["https://shop.example.com"], "allowedCardNetworks": ["VISA", "MASTERCARD"],
                       "allowedPaymentTypes": ["PANENTRY"], "country": "US", "locale": "en_US",
                       "data": {"orderInformation": {"amountDetails": {"totalAmount": amount, "currency": currency}}},
                       "completeMandate": {"type": "AUTH"}})
    r = requests.post(BASE + "/uc/v1/sessions", data=body, headers=_headers("post", "/uc/v1/sessions", body), timeout=30)
    return r.text

def capture(payment_id, amount):
    path = f"/pts/v2/payments/{payment_id}/captures"
    body = json.dumps({"orderInformation": {"amountDetails": {"totalAmount": amount, "currency": "USD"}}})
    return requests.post(BASE + path, data=body, headers=_headers("post", path, body), timeout=30).status_code == 201
