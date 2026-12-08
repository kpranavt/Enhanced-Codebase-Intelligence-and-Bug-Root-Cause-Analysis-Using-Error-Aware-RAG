// Client-side shopping cart used by the storefront.

export class Cart {
  constructor() {
    this.items = [];
  }

  addItem(product, qty) {
    const existing = this.items.find((item) => item.product.sku === product.sku);
    if (existing) {
      existing.qty += qty;
    } else {
      this.items.push({ product, qty });
    }
  }

  removeItem(sku) {
    this.items = this.items.filter((item) => item.product.sku !== sku);
  }

  cartTotal() {
    return this.items.reduce((sum, item) => sum + item.product.price.amount * item.qty, 0);
  }
}

export function formatPrice(amount, currency) {
  return new Intl.NumberFormat("en-US", { style: "currency", currency }).format(amount);
}
