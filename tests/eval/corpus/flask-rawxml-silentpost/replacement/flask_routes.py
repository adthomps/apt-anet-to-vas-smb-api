from flask import Blueprint, abort, render_template, request

from . import gateway

bp = Blueprint("shop", __name__)

RECEIPT_URL = "https://shop.example.com/thanks"
CANCEL_URL = "https://shop.example.com/cart"


@bp.route("/checkout", methods=["GET"])
def checkout_page():
    return render_template("checkout.html", capture_context=gateway.create_session(request.args["amount"]))


@bp.route("/checkout", methods=["POST"])
def checkout_submit():
    payment_id = gateway.authorize(request.form["transientToken"], request.form["amount"])
    return {"id": payment_id, "receipt": RECEIPT_URL, "cancel": CANCEL_URL}


@bp.route("/admin/ship/<payment_id>", methods=["POST"])
def ship(payment_id):
    return {"captured": gateway.capture(payment_id, request.form["amount"])}


@bp.route("/vas/webhooks", methods=["POST"])
def vas_webhook():
    signature = request.headers.get("v-c-signature", "")
    if not signature:
        abort(401)
    return "", 200
