"""Seed a new database with deterministic e-commerce demo data.

The original project called this a Kaggle loader, but it generated synthetic
rows and inserted them directly with pandas. Keeping the seed path in the ORM
makes it portable across SQLite and PostgreSQL, and ensures model defaults are
applied consistently.
"""
from datetime import datetime, timedelta

from backend.database.connection import SessionLocal, init_db
from backend.database.models import Customer, Inventory, Order, OrderItem, Product


PRODUCTS = [
    ("SKU-1001", "Wireless Headphones", "Electronics", 129.99, 62.00, 14),
    ("SKU-1002", "Mechanical Keyboard", "Electronics", 89.99, 40.00, 7),
    ("SKU-1003", "Stainless Water Bottle", "Home", 24.99, 8.50, 42),
    ("SKU-1004", "Running Shoes", "Sports", 109.99, 48.00, 5),
    ("SKU-1005", "Canvas Tote Bag", "Clothing", 19.99, 6.00, 30),
]

CUSTOMERS = [
    ("maya@example.com", "Maya Patel", "VIP", 1840.00),
    ("liam@example.com", "Liam Chen", "Premium", 990.00),
    ("noah@example.com", "Noah Williams", "Standard", 420.00),
]


def load_sample_data() -> None:
    """Create demo data once; never overwrite existing operational data."""
    init_db()
    db = SessionLocal()
    try:
        if db.query(Product).first() or db.query(Customer).first() or db.query(Order).first():
            print("Database already contains data; demo seed skipped.")
            return

        products = []
        for sku, name, category, price, cost, quantity in PRODUCTS:
            product = Product(sku=sku, name=name, category=category, price=price, cost=cost, description=name)
            db.add(product)
            products.append((product, quantity))
        db.flush()

        customers = []
        for email, name, segment, lifetime_value in CUSTOMERS:
            customer = Customer(email=email, name=name, segment=segment, lifetime_value=lifetime_value)
            db.add(customer)
            customers.append(customer)
        db.flush()

        for product, quantity in products:
            db.add(Inventory(
                product_id=product.id,
                quantity_on_hand=quantity,
                reorder_point=10,
                reorder_quantity=25,
                warehouse_location="A-01",
            ))

        now = datetime.utcnow()
        orders = [
            ("ORD-1001", customers[0], products[0][0], 2, "completed", 7),
            ("ORD-1002", customers[1], products[1][0], 1, "shipped", 3),
            ("ORD-1003", customers[2], products[0][0], 1, "pending", 1),
            ("ORD-1004", customers[0], products[3][0], 1, "completed", 12),
        ]
        for number, customer, product, quantity, status, days_ago in orders:
            order = Order(
                order_number=number,
                customer_id=customer.id,
                order_date=now - timedelta(days=days_ago),
                total_amount=round(product.price * quantity, 2),
                status=status,
            )
            db.add(order)
            db.flush()
            db.add(OrderItem(order_id=order.id, product_id=product.id, quantity=quantity, unit_price=product.price))

        db.commit()
        print("Demo data loaded successfully.")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    load_sample_data()
