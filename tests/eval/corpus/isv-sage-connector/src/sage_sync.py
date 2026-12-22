"""Post Authorize.Net settled transactions to Sage Accounting (api.accounting.sage.com)."""
import requests

SAGE = "https://api.accounting.sage.com/v3.1"
ANET = "https://api.authorize.net/xml/v1/request.api"
def fetch_unsettled(login, key):
    body = {"getUnsettledTransactionListRequest": {"merchantAuthentication": {"name": login, "transactionKey": key}}}
    return requests.post(ANET, json=body).json()
