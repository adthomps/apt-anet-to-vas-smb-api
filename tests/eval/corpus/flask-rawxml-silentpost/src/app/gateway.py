"""Hand-rolled Authorize.Net XML client (no SDK)."""
import os

import requests
from lxml import etree

ANET_URL = os.environ.get("ANET_URL", "https://apitest.authorize.net/xml/v1/request.api")
NS = "AnetApi/xml/v1/schema/AnetApiSchema.xsd"


def _auth_xml():
    return (
        "<merchantAuthentication>"
        f"<name>{os.environ['ANET_LOGIN_ID']}</name>"
        f"<transactionKey>{os.environ['ANET_TRANS_KEY']}</transactionKey>"
        "</merchantAuthentication>"
    )


def authorize(opaque_descriptor, opaque_value, amount, invoice):
    """Accept.js nonce -> authOnlyTransaction; captured later at ship time."""
    body = f"""<?xml version="1.0" encoding="utf-8"?>
<createTransactionRequest xmlns="{NS}">
  {_auth_xml()}
  <transactionRequest>
    <transactionType>authOnlyTransaction</transactionType>
    <amount>{amount}</amount>
    <payment><opaqueData><dataDescriptor>{opaque_descriptor}</dataDescriptor><dataValue>{opaque_value}</dataValue></opaqueData></payment>
    <order><invoiceNumber>{invoice}</invoiceNumber></order>
  </transactionRequest>
</createTransactionRequest>"""
    r = requests.post(ANET_URL, data=body.encode(), headers={"Content-Type": "text/xml"}, timeout=30)
    doc = etree.fromstring(r.content)
    return doc.findtext(f".//{{{NS}}}transId"), doc.findtext(f".//{{{NS}}}responseCode")


def capture(trans_id, amount):
    body = f"""<?xml version="1.0" encoding="utf-8"?>
<createTransactionRequest xmlns="{NS}">
  {_auth_xml()}
  <transactionRequest>
    <transactionType>priorAuthCaptureTransaction</transactionType>
    <amount>{amount}</amount>
    <refTransId>{trans_id}</refTransId>
  </transactionRequest>
</createTransactionRequest>"""
    r = requests.post(ANET_URL, data=body.encode(), headers={"Content-Type": "text/xml"}, timeout=30)
    return etree.fromstring(r.content).findtext(f".//{{{NS}}}responseCode")
