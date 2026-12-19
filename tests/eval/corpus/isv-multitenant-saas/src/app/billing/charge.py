"""Charge a tenant's customer using that tenant's own Authorize.Net account."""
from authorizenet import apicontractsv1
from authorizenet.apicontrollers import createTransactionController
from authorizenet.constants import constants
from app.models.tenant_gateway import TenantGatewayCredentials
from app.crypto import kms_decrypt

SOLUTION_ID = "AAA100302"  # our Authorize.Net reseller solution ID

def charge_for_tenant(session, tenant_id, opaque_data, amount, invoice_number):
    creds = session.get(TenantGatewayCredentials, tenant_id)
    auth = apicontractsv1.merchantAuthenticationType()
    auth.name = creds.anet_api_login_id
    auth.transactionKey = kms_decrypt(creds.anet_transaction_key_encrypted)

    payment = apicontractsv1.paymentType()
    payment.opaqueData = apicontractsv1.opaqueDataType()
    payment.opaqueData.dataDescriptor = opaque_data["dataDescriptor"]
    payment.opaqueData.dataValue = opaque_data["dataValue"]

    tx = apicontractsv1.transactionRequestType()
    tx.transactionType = "authCaptureTransaction"
    tx.amount = amount
    tx.payment = payment
    tx.solution = apicontractsv1.solutionType()
    tx.solution.id = SOLUTION_ID
    order = apicontractsv1.orderType()
    order.invoiceNumber = invoice_number
    tx.order = order

    req = apicontractsv1.createTransactionRequest()
    req.merchantAuthentication = auth
    req.transactionRequest = tx
    ctrl = createTransactionController(req)
    if creds.environment == "production":
        ctrl.setenvironment(constants.PRODUCTION)
    ctrl.execute()
    return ctrl.getresponse()
