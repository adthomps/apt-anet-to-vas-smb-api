"""SOAP and reporting regexes shared by detection and destination locks."""

from __future__ import annotations

import re

SOAP_ENDPOINT = re.compile(
    r"(?:api|apitest)\.authorize\.net/soap|Service\.asmx", re.I
)

REPORTING_CALLS = re.compile(
    r"get_?settled_?batch_?list|get_?transaction_?list(?:_?for_?customer)?"
    r"|get_?unsettled_?transaction_?list|get_?transaction_?details|get_?batch_?statistics",
    re.I,
)

SOAP_CHARGE = re.compile(
    r"CreateCustomerProfileTransaction|profileTrans(?:AuthCapture|AuthOnly|CaptureOnly|PriorAuthCapture)"
    r"|CreateTransaction",
    re.I,
)
