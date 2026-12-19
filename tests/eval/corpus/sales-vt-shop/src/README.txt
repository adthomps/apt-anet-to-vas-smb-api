Bakery back office. We take phone orders and key them into the Authorize.Net Virtual Terminal
(Merchant Interface, account.authorize.net). Monthly wholesale invoices go out with the script
in scripts/send_invoices.py, which uses the Authorize.Net invoicing (Email invoice / "Invoicing" in the
Merchant Interface) via the API. No website checkout.
