"""Authorize.Net AcceptUI. Only one-time opaque payment data crosses checkout."""

import hashlib
import hmac
import json
import os
import re
import secrets
import urllib.request
from decimal import Decimal, InvalidOperation

from . import payments
from .common import Invalid, check, field

CAPTURED = ("capturedPendingSettlement", "settledSuccessfully")
REFUNDED = ("refundPendingSettlement", "refundSettledSuccessfully")
PAYMENT_ERROR = (
    "Payment needs review. Do not submit a second payment. Contact the store."
)


def enabled():
    return os.getenv("PAYMENT_GATEWAY", "stripe") == "authorize"


def live():
    return os.getenv("ANET_MODE", "sandbox") == "live"


def bind(db, us):
    if not us or os.getenv("ANET_MODE", "sandbox") not in ("sandbox", "live"):
        raise SystemExit(
            "Authorize.Net requires a US database and sandbox or live mode."
        )
    if not all(
        os.getenv("ANET_" + k) for k in ("LOGIN_ID", "CLIENT_KEY", "TRANSACTION_KEY")
    ) or not re.fullmatch(r"[a-fA-F0-9]{128}", os.getenv("ANET_SIGNATURE_KEY", "")):
        raise SystemExit("Missing Authorize.Net merchant credentials or signature key.")
    if live() and (
        os.getenv("ANET_LIVE_AUTHORIZED") != "1"
        or os.getenv("ANET_SECURITY_VERIFIED") != "1"
        or not os.getenv("BILLING_DESCRIPTOR", "").strip()
    ):
        raise SystemExit(
            "Confirm merchant approval, billing descriptor and gateway security settings."
        )
    mode = "authorize-live" if live() else "authorize-sandbox"
    prior = db.execute("SELECT mode FROM payment_environment").fetchone()
    if prior and prior[0] != mode:
        raise SystemExit("Use a separate database for each gateway and environment.")
    db.execute("INSERT OR IGNORE INTO payment_environment VALUES(?)", (mode,))
    account = hashlib.sha256(os.environ["ANET_LOGIN_ID"].encode()).hexdigest()
    saved = db.execute(
        "SELECT value FROM settings WHERE key='gatewayAccount'"
    ).fetchone()
    if saved and saved[0] != account:
        raise SystemExit("Check the configured merchant account for this database.")
    db.execute("INSERT OR IGNORE INTO settings VALUES('gatewayAccount',?)", (account,))


def public():
    return {
        "login": os.environ["ANET_LOGIN_ID"],
        "client": os.environ["ANET_CLIENT_KEY"],
        "sandbox": not live(),
        "descriptor": os.getenv("BILLING_DESCRIPTOR", ""),
    }


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(method, **body):
    auth = {
        "name": os.environ["ANET_LOGIN_ID"],
        "transactionKey": os.environ["ANET_TRANSACTION_KEY"],
    }
    host = "api.authorize.net" if live() else "apitest.authorize.net"
    payload = {method + "Request": {"merchantAuthentication": auth, **body}}
    req = urllib.request.Request(
        "https://" + host + "/xml/v1/request.api",
        json.dumps(payload).encode(),
        {"Content-Type": "application/json"},
    )
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=20) as response:
            result = json.loads(
                response.read(1024 * 1024).decode("utf-8-sig"), parse_float=Decimal
            )
    except (OSError, ValueError):
        raise Invalid(PAYMENT_ERROR, 503) from None
    check(isinstance(result, dict), PAYMENT_ERROR, 503)
    return result


def details(remote):
    check(
        re.fullmatch("[1-9][0-9]{0,24}", remote), "Invalid transaction reference.", 409
    )
    result = request("getTransactionDetails", transId=remote)
    transaction = result.get("transaction") or {}
    check(
        str(transaction.get("transId")) == remote
        and transaction.get("currencyCode", "USD") == "USD",
        "Unverified transaction.",
        409,
    )
    return transaction


def cents(value):
    try:
        amount = Decimal(str(value)) * 100
        check(
            amount.is_finite() and amount == int(amount) and 0 <= amount < 100000000,
            "Invalid gateway amount.",
            409,
        )
        return int(amount)
    except (InvalidOperation, ValueError, OverflowError):
        raise Invalid("Invalid gateway amount.", 409) from None


def validate_token(data):
    opaque = data.get("opaqueData")
    check(
        isinstance(opaque, dict)
        and set(opaque) == {"dataDescriptor", "dataValue"}
        and opaque.get("dataDescriptor") == "COMMON.ACCEPT.INAPP.PAYMENT"
        and isinstance(opaque.get("dataValue"), str)
        and re.fullmatch(r"[a-zA-Z0-9_./+=-]{25,8192}", opaque["dataValue"]),
        "Enter your card through the secure payment form.",
    )
    return opaque


def reserve(db, oid, amount):
    db.execute(
        "INSERT INTO gateway_attempts(ref,oid,kind,amount,status) VALUES(?,?,'sale',?,'pending')",
        (oid, oid, amount),
    )
    db.execute("UPDATE orders SET session=? WHERE id=?", ("anet_" + oid, oid))


def result_code(result):
    tx = result.get("transactionResponse") or {}
    code, remote = str(tx.get("responseCode", "")), str(tx.get("transId", ""))
    check(
        code == "2"
        or (code in ("1", "4") and re.fullmatch("[1-9][0-9]{0,24}", remote)),
        PAYMENT_ERROR,
        409,
    )
    return tx, code, remote


def matches(tx):
    # AcceptUI collects billing ZIP and security code. Unavailable checks require review.
    return tx.get("avsResultCode", tx.get("AVSResponse")) in ("Y", "X", "Z") and (
        tx.get("cvvResultCode", tx.get("cardCodeResponse")) == "M"
    )


def hold(db, oid, remote, reason):
    db.execute(
        """INSERT OR IGNORE INTO payment_reviews(id,intent,status,closed)
                  VALUES(?,?,'review',0)""",
        ("anet_" + remote, remote),
    )
    db.execute(
        "INSERT INTO records(order_id,event,detail) VALUES(?,'Payment under review',?)",
        (oid, reason),
    )


def finalize(db, oid, remote, status, paid, release):
    order = db.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
    check(order, "Unknown order.", 409)
    if order["payment"] != "pending":
        check(order["intent"] == remote, "Payment already processed.", 409)
        return
    db.execute(
        "UPDATE gateway_attempts SET status=?,remote=? WHERE ref=?",
        (status, remote, oid),
    )
    if status == "declined":
        release(db, order)
        db.execute(
            "UPDATE orders SET payment='cancelled',state='cancelled' WHERE id=?", (oid,)
        )
        db.execute(
            "INSERT INTO records(order_id,event) VALUES(?,'Checkout failed')", (oid,)
        )
    elif status == "review":
        hold(db, oid, remote, "Gateway or card verification")
    else:
        paid(db, order, remote, live=live())


def charge(db, order, opaque, paid, release):
    oid = order["id"]
    response = request(
        "createTransaction",
        refId=oid,
        transactionRequest={
            "transactionType": "authCaptureTransaction",
            "amount": f"{order['total'] / 100:.2f}",
            "payment": {"opaqueData": opaque},
            "order": {"invoiceNumber": oid},
            "customer": {"email": order["email"]},
        },
    )
    tx, code, remote = result_code(response)
    status = (
        "declined"
        if code == "2"
        else "paid"
        if code == "1" and matches(tx)
        else "review"
    )
    db.execute("BEGIN IMMEDIATE")
    finalize(db, oid, remote, status, paid, release)
    db.commit()
    check(status != "declined", "Payment declined. Your cart is saved.", 402)
    check(status == "paid", PAYMENT_ERROR, 409)
    return {"tracking": order["tracking"], "url": "/?track=" + order["tracking"]}


def verify_sale(order, tx):
    check(
        (tx.get("order") or {}).get("invoiceNumber") == order["id"]
        and tx.get("transactionType") == "authCaptureTransaction"
        and cents(tx.get("authAmount")) == order["total"]
        and (
            tx.get("transactionStatus") != "settledSuccessfully"
            or cents(tx.get("settleAmount", tx.get("authAmount"))) == order["total"]
        )
        and (not order["intent"] or order["intent"] == str(tx.get("transId"))),
        "Payment reference or total does not match this order.",
        409,
    )


def refund_result(order, attempt, remote, status):
    return {
        "id": remote,
        "amount": attempt["amount"],
        "payment_intent": order["intent"],
        "currency": "usd",
        "status": status,
    }


def refund(db, order, attempt, adjust):
    oid, remote, amount = order["id"], order["intent"], attempt["amount"]
    current = db.execute(
        "SELECT * FROM gateway_attempts WHERE refund_key=?", (attempt["id"],)
    ).fetchone()
    if current:
        check(
            current["remote"],
            "Check the original gateway request before retrying.",
            409,
        )
        return sync_refund(db, order, current, details(current["remote"]), adjust)
    tx = details(remote)
    verify_sale(order, tx)
    state = tx["transactionStatus"]
    check(state in CAPTURED, "Review the transaction status before refunding.", 409)
    void = state == "capturedPendingSettlement"
    if void and amount != order["total"]:
        raise Invalid(
            "Partial refunds require settlement. Reconcile after settlement.", 409
        )
    ref = "R" + secrets.token_hex(9)
    if void:
        body = {"transactionType": "voidTransaction", "refTransId": remote}
    else:
        last = str(tx.get("payment", {}).get("creditCard", {}).get("cardNumber", ""))[
            -4:
        ]
        check(re.fullmatch("[0-9]{4}", last), "Missing masked card reference.", 409)
        body = {
            "transactionType": "refundTransaction",
            "amount": f"{amount / 100:.2f}",
            "payment": {"creditCard": {"cardNumber": last, "expirationDate": "XXXX"}},
            "refTransId": remote,
            "order": {"invoiceNumber": ref},
        }
    # Commit before network I/O. A timeout must never trigger a second charge or refund.
    db.execute(
        """INSERT INTO gateway_attempts(ref,oid,kind,amount,refund_key,status)
                  VALUES(?,?,?,?,?,'pending')""",
        (ref, oid, "void" if void else "refund", amount, attempt["id"]),
    )
    db.commit()
    result = request("createTransaction", refId=ref, transactionRequest=body)
    _, code, ident = result_code(result)
    db.execute("BEGIN IMMEDIATE")
    current = db.execute(
        "SELECT * FROM gateway_attempts WHERE ref=?", (ref,)
    ).fetchone()
    if current["status"] != "pending":
        return
    status = (
        "failed" if code == "2" else "succeeded" if void and code == "1" else "pending"
    )
    if status == "failed":
        ident = ref
    db.execute(
        "UPDATE gateway_attempts SET remote=?,status=? WHERE ref=?",
        (ident, status, ref),
    )
    payments.apply(
        db, order, refund_result(order, attempt, ident, status), adjust, attempt["id"]
    )


def sync_refund(db, order, attempt, tx, adjust):
    remote = str(tx["transId"])
    state = tx["transactionStatus"]
    if attempt["kind"] == "void":
        verify_sale(order, tx)
        check(state == "voided", "Void not confirmed.", 409)
        status = "succeeded"
    else:
        check(
            tx.get("transactionType") == "refundTransaction"
            and str(tx.get("refTransId")) == order["intent"]
            and (tx.get("order") or {}).get("invoiceNumber") == attempt["ref"]
            and cents(tx.get("authAmount")) == attempt["amount"]
            and state in (*REFUNDED, "declined", "voided"),
            "Unverified credit.",
            409,
        )
        status = (
            "succeeded"
            if state == "refundSettledSuccessfully"
            else "pending"
            if state == "refundPendingSettlement"
            else "failed"
        )
    check(attempt["remote"] in (None, remote), "Credit reference mismatch.", 409)
    db.execute(
        "UPDATE gateway_attempts SET remote=?,status=? WHERE ref=?",
        (remote, status, attempt["ref"]),
    )
    payments.apply(
        db,
        order,
        refund_result(order, attempt, remote, status),
        adjust,
        attempt["refund_key"],
    )


def synchronize(db, tx, paid, release, adjust, expected=None):
    ref = (tx.get("order") or {}).get("invoiceNumber")
    attempt = db.execute(
        "SELECT * FROM gateway_attempts WHERE ref=?", (ref,)
    ).fetchone()
    check(
        attempt and (not expected or expected == attempt["oid"]),
        "No matching store request.",
        409,
    )
    oid = attempt["oid"]
    order = db.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
    if attempt["kind"] == "refund":
        sync_refund(db, order, attempt, tx, adjust)
        return
    verify_sale(order, tx)
    remote = str(tx["transId"])
    check(
        attempt["remote"] in (None, remote), "Duplicate transaction needs review.", 409
    )
    state = tx["transactionStatus"]
    if state == "voided" and order["intent"]:
        void = db.execute(
            "SELECT * FROM gateway_attempts WHERE oid=? AND kind='void' ORDER BY rowid DESC",
            (oid,),
        ).fetchone()
        if void:
            sync_refund(db, order, void, tx, adjust)
        else:
            hold(db, oid, remote, "External void")
        return
    if order["payment"] == "pending":
        status = (
            "declined"
            if state in ("declined", "voided", "expired", "failedReview")
            else "paid"
            if state in CAPTURED and matches(tx)
            else "review"
        )
        if status == "paid":
            db.execute(
                "DELETE FROM payment_reviews WHERE id=? AND status='review'",
                ("anet_" + remote,),
            )
        finalize(db, oid, remote, status, paid, release)
    elif state not in CAPTURED:
        hold(db, oid, remote, "Unconfirmed payment")


def webhook(db, raw, signature, paid, release, adjust):
    digest = hmac.new(
        bytes.fromhex(os.environ["ANET_SIGNATURE_KEY"]), raw, hashlib.sha512
    ).hexdigest()
    check(
        signature.isascii()
        and hmac.compare_digest(signature.lower(), "sha512=" + digest),
        "Invalid webhook signature.",
        403,
    )
    event = json.loads(raw)
    check(isinstance(event, dict) and isinstance(event.get("payload"), dict))
    kind = field(event, "eventType")
    key = field(event, "notificationId")
    if db.execute("SELECT 1 FROM provider_events WHERE id=?", (key,)).fetchone():
        return {"ok": True}
    check(kind.startswith("net.authorize.payment."), "Unsupported event.")
    tx = details(str(event["payload"].get("id", "")))
    db.execute("BEGIN IMMEDIATE")
    if db.execute(
        "INSERT OR IGNORE INTO provider_events(id,kind) VALUES(?,?)", (key, kind)
    ).rowcount:
        synchronize(db, tx, paid, release, adjust)
    return {"ok": True}


def reconcile(db, order, adjust):
    tx = details(order["intent"])
    verify_sale(order, tx)
    oid = order["id"]
    remote = 0
    status = "matched"
    for attempt in db.execute(
        "SELECT * FROM gateway_attempts WHERE oid=? AND kind!='sale'", (oid,)
    ).fetchall():
        if attempt["status"] == "failed":
            continue
        if not attempt["remote"]:
            status = "needs review"
            continue
        credit = details(attempt["remote"]) if attempt["kind"] == "refund" else tx
        sync_refund(db, order, attempt, credit, adjust)
        if credit["transactionStatus"] in ("voided", "refundSettledSuccessfully") and (
            attempt["kind"] == "void" or credit["transactionStatus"] != "voided"
        ):
            remote += attempt["amount"]
        elif credit["transactionStatus"] == "refundPendingSettlement":
            status = "pending"
    current = db.execute("SELECT payment FROM orders WHERE id=?", (oid,)).fetchone()[0]
    local = order["total"] if current == "refunded" else payments.returned(db, oid)
    if local != remote or (
        tx["transactionStatus"] not in CAPTURED
        and not (tx["transactionStatus"] == "voided" and remote == order["total"])
    ):
        status = "mismatch"
    db.execute(
        """INSERT OR REPLACE INTO reconciliation(order_id,captured,refunded,status)
                  VALUES(?,?,?,?)""",
        (oid, order["total"], remote, status),
    )
    return oid
