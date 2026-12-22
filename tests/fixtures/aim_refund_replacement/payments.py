import os

import requests

VAS_HOST = "https://apitest.visaacceptance.com"


def charge(jwt_headers, body):
    return requests.post(VAS_HOST + "/pts/v2/payments", json=body, headers=jwt_headers)


def refund_vas(jwt_headers, payment_id, body):
    return requests.post(f"{VAS_HOST}/pts/v2/payments/{payment_id}/refunds", json=body, headers=jwt_headers)


def refund_legacy_anet(trans_id, amount, last4):
    """Refund a payment taken on Authorize.Net before cutover. Retire after the refund window."""
    body = {
        "createTransactionRequest": {
            "merchantAuthentication": {"name": os.environ["ANET_API_LOGIN_ID"], "transactionKey": os.environ["ANET_TRANSACTION_KEY"]},
            "transactionRequest": {
                "transactionType": "refundTransaction",
                "amount": amount,
                "payment": {"creditCard": {"cardNumber": last4, "expirationDate": "XXXX"}},
                "refTransId": trans_id,
            },
        }
    }
    return requests.post("https://apitest.authorize.net/xml/v1/request.api", json=body)
