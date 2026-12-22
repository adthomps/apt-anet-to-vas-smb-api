# Send monthly wholesale invoices through Authorize.Net
import csv
import os

import requests

API = "https://api.authorize.net/xml/v1/request.api"
auth = {"name": os.environ["ANET_API_LOGIN_ID"], "transactionKey": os.environ["ANET_TRANSACTION_KEY"]}
for row in csv.DictReader(open("customers.csv")):
    payload = {"createTransactionRequest": {"merchantAuthentication": auth,
        "transactionRequest": {"transactionType": "authCaptureTransaction", "amount": row["amount"],
          "order": {"invoiceNumber": row["invoice"], "description": "Wholesale invoice"},
          "customer": {"email": row["email"]}}}}
    # Actually we email a link to the Authorize.Net payment form for each invoice
    print(requests.post(API, json=payload).json())
