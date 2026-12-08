from billing.invoice import Invoice, late_fee
from storage.cache import Cache

payment_cache = Cache(ttl_seconds=300)


def charge_card(gateway, card_token: str, amount: float) -> dict:
    """Send a charge to the payment gateway and return its receipt."""
    if amount <= 0:
        raise ValueError("Charge amount must be positive")
    response = gateway.charge(token=card_token, amount_cents=int(amount * 100))
    return {"id": response["transaction_id"], "amount": amount}


def pay_invoice(gateway, invoice: Invoice, card_token: str, invoice_date, paid_date) -> dict:
    """Charge the invoice total plus any late fee."""
    total = invoice.total()
    fee = late_fee(invoice_date, paid_date, total)
    receipt = charge_card(gateway, card_token, total + fee)
    payment_cache.set(invoice.customer_id, receipt)
    return receipt


def refund_payment(gateway, receipt: dict, amount: float) -> dict:
    """Refund part or all of a previous charge."""
    if amount > receipt["amount"]:
        raise ValueError("Refund exceeds original charge")
    return gateway.refund(transaction_id=receipt["id"], amount_cents=int(amount * 100))
