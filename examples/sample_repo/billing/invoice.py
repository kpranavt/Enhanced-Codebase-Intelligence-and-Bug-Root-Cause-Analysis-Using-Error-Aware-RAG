from utils.dates import days_between


class Invoice:
    """A customer invoice with line items and an optional discount."""

    def __init__(self, customer_id: str, items: list, discount_pct: float = 0.0):
        self.customer_id = customer_id
        self.items = items
        self.discount_pct = discount_pct

    def subtotal(self) -> float:
        """Sum of quantity * unit price for every line item."""
        return sum(item["qty"] * item["unit_price"] for item in self.items)

    def apply_discount(self, amount: float) -> float:
        """Reduce the amount by the invoice discount percentage."""
        return amount - amount * self.discount_pct

    def total(self) -> float:
        """Subtotal after discount, rounded to cents."""
        return round(self.apply_discount(self.subtotal()), 2)

    def average_item_price(self) -> float:
        """Average unit price across all line items."""
        return sum(item["unit_price"] for item in self.items) / len(self.items)


def late_fee(invoice_date, paid_date, total: float) -> float:
    """Charge 1.5% per 30 days late after a 30-day grace period."""
    days = days_between(invoice_date, paid_date)
    if days <= 30:
        return 0.0
    periods = (days - 30) // 30
    return round(total * 0.015 * periods, 2)
