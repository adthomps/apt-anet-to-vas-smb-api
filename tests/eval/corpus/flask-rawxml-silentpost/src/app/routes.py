import hashlib
import hmac
import os

from flask import Blueprint, abort, render_template, request

from . import gateway

bp = Blueprint("shop", __name__)


@bp.route("/checkout", methods=["GET"])
def checkout_page():
    return render_template("checkout.html",
                           client_key=os.environ["ANET_PUBLIC_CLIENT_KEY"],
                           login_id=os.environ["ANET_LOGIN_ID"])


@bp.route("/checkout", methods=["POST"])
def checkout_submit():
    trans_id, code = gateway.authorize(request.form["dataDescriptor"], request.form["dataValue"],
                                       request.form["amount"], request.form["invoice"])
    return {"transId": trans_id, "approved": code == "1"}


@bp.route("/admin/ship/<trans_id>", methods=["POST"])
def ship(trans_id):
    return {"captured": gateway.capture(trans_id, request.form["amount"]) == "1"}


@bp.route("/anet/silent-post", methods=["POST"])
def silent_post():
    """Legacy Silent Post URL configured in the Merchant Interface.
    ARB recurring results (x_subscription_id) arrive here."""
    sha2 = request.form.get("x_SHA2_Hash", "")
    fields = "^" + "^".join([request.form.get("x_trans_id", ""), request.form.get("x_amount", "")]) + "^"
    key = bytes.fromhex(os.environ["ANET_SIGNATURE_KEY"])
    expected = hmac.new(key, fields.encode(), hashlib.sha512).hexdigest().upper()
    if not hmac.compare_digest(expected, sha2.upper()):
        abort(401)
    if request.form.get("x_subscription_id") and request.form.get("x_response_code") != "1":
        # mark membership past due
        pass
    return "", 200
