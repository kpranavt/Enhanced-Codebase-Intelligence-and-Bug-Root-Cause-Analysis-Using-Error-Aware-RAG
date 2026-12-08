from billing.invoice import Invoice
from billing.payments import pay_invoice


class OrderService:
    """Creates orders and checks them out through billing."""

    def __init__(self, inventory: dict, gateway):
        self.inventory = inventory
        self.gateway = gateway

    def reserve_stock(self, sku: str, qty: int) -> None:
        """Decrease available stock for a SKU."""
        available = self.inventory[sku]
        if qty > available:
            raise ValueError(f"Only {available} units of {sku} left")
        self.inventory[sku] = available - qty

    def create_order(self, customer_id: str, lines: list) -> Invoice:
        """Reserve stock for every line and build the invoice."""
        for line in lines:
            self.reserve_stock(line["sku"], line["qty"])
        return Invoice(customer_id, lines)

    def checkout(self, customer_id: str, lines: list, card_token: str, today: str) -> dict:
        invoice = self.create_order(customer_id, lines)
        return pay_invoice(self.gateway, invoice, card_token, today, today)
