import hashlib
import hmac
import os

from flask import Blueprint, abort, render_template, request

from . import gateway

bp = Blueprint("shop", __name__)

@bp.route("/checkout", methods=["GET"])
def checkout_page():
    return render_template("checkout.html", capture_context=gateway.create_session(request.args["amount"]))

@bp.route("/admin/ship/<trans_id>", methods=["POST"])
def ship(trans_id):
    return {"captured": gateway.capture(trans_id, request.form["amount"])}

@bp.route("/anet/silent-post", methods=["POST"])
def silent_post():
    sha2 = request.form.get("x_SHA2_Hash", "")
    key = bytes.fromhex(os.environ["ANET_SIGNATURE_KEY"])
    if not hmac.compare_digest(hmac.new(key, b"^", hashlib.sha512).hexdigest().upper(), sha2.upper()):
        abort(401)
    return "", 200
