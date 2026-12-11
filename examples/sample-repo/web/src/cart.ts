export interface CartItem {
  sku: string;
  name: string;
  unitPrice: number;
  quantity: number;
}

export enum CartEvent {
  ItemAdded = "item-added",
  ItemRemoved = "item-removed",
  Cleared = "cleared",
}

type Listener = (event: CartEvent, item?: CartItem) => void;

/**
 * Shopping cart kept in the browser, persisted to localStorage and observable
 * by UI components.
 */
export class ShoppingCart {
  private items = new Map<string, CartItem>();
  private listeners: Listener[] = [];

  constructor(private readonly storageKey = "cart") {
    const saved = localStorage.getItem(this.storageKey);
    if (saved) {
      for (const item of JSON.parse(saved) as CartItem[]) {
        this.items.set(item.sku, item);
      }
    }
  }

  subscribe(listener: Listener): () => void {
    this.listeners.push(listener);
    return () => {
      this.listeners = this.listeners.filter((l) => l !== listener);
    };
  }

  add(item: CartItem): void {
    const existing = this.items.get(item.sku);
    const merged = existing ? { ...existing, quantity: existing.quantity + item.quantity } : item;
    this.items.set(item.sku, merged);
    this.persist();
    this.emit(CartEvent.ItemAdded, merged);
  }

  remove(sku: string): void {
    const item = this.items.get(sku);
    if (item && this.items.delete(sku)) {
      this.persist();
      this.emit(CartEvent.ItemRemoved, item);
    }
  }

  total(): number {
    let sum = 0;
    for (const item of this.items.values()) {
      sum += item.unitPrice * item.quantity;
    }
    return Math.round(sum * 100) / 100;
  }

  private persist(): void {
    localStorage.setItem(this.storageKey, JSON.stringify([...this.items.values()]));
  }

  private emit(event: CartEvent, item?: CartItem): void {
    this.listeners.forEach((listener) => listener(event, item));
  }
}
