"""Obviously fake eval fixture: nightly settlement report from Authorize.Net (reporting only)."""
import os

from authorizenet import apicontractsv1
from authorizenet.apicontrollers import (
    getSettledBatchListController,
    getTransactionListController,
)


def _auth():
    auth = apicontractsv1.merchantAuthenticationType()
    auth.name = os.environ["ANET_API_LOGIN_ID"]
    auth.transactionKey = os.environ["ANET_TRANSACTION_KEY"]
    return auth


def settled_batches(first, last):
    req = apicontractsv1.getSettledBatchListRequest()
    req.merchantAuthentication = _auth()
    req.includeStatistics = True
    req.firstSettlementDate = first
    req.lastSettlementDate = last
    ctrl = getSettledBatchListController(req)
    ctrl.execute()
    return ctrl.getresponse()


def batch_transactions(batch_id):
    req = apicontractsv1.getTransactionListRequest()
    req.merchantAuthentication = _auth()
    req.batchId = batch_id
    ctrl = getTransactionListController(req)
    ctrl.execute()
    return ctrl.getresponse()
