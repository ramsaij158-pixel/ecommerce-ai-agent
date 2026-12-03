from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app import app
from backend.database.connection import get_db
from backend.database.models import AdminUser, Base, Customer, Inventory, Order, OrderItem, Product
from backend.llm.client import groq_client
from backend.utils.security import hash_password


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(engine)

    db = session_factory()
    product = Product(sku="DEMO-HEADPHONES", name="Demo Headphones", category="Electronics", price=100, cost=45)
    low_stock_product = Product(sku="DEMO-KEYBOARD", name="Demo Keyboard", category="Electronics", price=80, cost=35)
    customer = Customer(email="buyer@example.com", name="Demo Buyer", segment="Premium", lifetime_value=400)
    admin = AdminUser(email="admin@example.com", password_hash=hash_password("admin-password"))
    db.add_all([admin, product, low_stock_product, customer])
    db.flush()
    db.add_all([
        Inventory(product_id=product.id, quantity_on_hand=20, reorder_point=5, reorder_quantity=10, warehouse_location="A-01"),
        Inventory(product_id=low_stock_product.id, quantity_on_hand=2, reorder_point=5, reorder_quantity=10, warehouse_location="A-02"),
    ])
    order = Order(
        order_number="DEMO-ORDER-1",
        customer_id=customer.id,
        order_date=datetime.utcnow() - timedelta(days=2),
        total_amount=200,
        status="pending",
    )
    db.add(order)
    db.flush()
    db.add(OrderItem(order_id=order.id, product_id=product.id, quantity=2, unit_price=100))
    db.commit()
    db.close()

    def override_get_db():
        test_db = session_factory()
        try:
            yield test_db
        finally:
            test_db.close()

    original_client = groq_client._client
    groq_client._client = None
    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        groq_client._client = original_client
        Base.metadata.drop_all(engine)
        engine.dispose()


def auth_headers(client: TestClient) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": "admin@example.com", "password": "admin-password"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_health_and_authentication(client: TestClient):
    assert client.get("/health").json()["status"] == "healthy"
    assert client.get("/api/products").status_code == 401
    assert client.post("/api/auth/login", json={"email": "admin@example.com", "password": "wrong"}).status_code == 401
    assert auth_headers(client)["Authorization"].startswith("Bearer ")


def test_password_change_replaces_credentials_and_refreshes_token(client: TestClient):
    headers = auth_headers(client)
    changed = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": "admin-password", "new_password": "new-admin-password"},
    )
    assert changed.status_code == 200
    new_headers = {"Authorization": f"Bearer {changed.json()['access_token']}"}
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    assert client.get("/api/auth/me", headers=new_headers).json() == {"email": "admin@example.com"}
    assert client.post(
        "/api/auth/login", json={"email": "admin@example.com", "password": "admin-password"}
    ).status_code == 401
    assert client.post(
        "/api/auth/login", json={"email": "admin@example.com", "password": "new-admin-password"}
    ).status_code == 200


def test_core_operations_and_analytics(client: TestClient):
    headers = auth_headers(client)

    created_product = client.post("/api/products", headers=headers, json={
        "sku": "DEMO-BOTTLE", "name": "Demo Bottle", "category": "Home", "price": 20, "cost": 7,
    })
    assert created_product.status_code == 200
    assert client.post("/api/products", headers=headers, json={
        "sku": "DEMO-BOTTLE", "name": "Duplicate", "category": "Home", "price": 20, "cost": 7,
    }).status_code == 409
    assert len(client.get("/api/products/search?q=Bottle", headers=headers).json()) == 1

    customers = client.get("/api/customers", headers=headers).json()
    customer_id = customers[0]["id"]
    order = client.post("/api/orders", headers=headers, json={
        "order_number": "DEMO-ORDER-2", "customer_id": customer_id, "total_amount": 80,
    })
    assert order.status_code == 200
    assert client.post(f"/api/orders/{order.json()['id']}/ship", headers=headers).json()["status"] == "shipped"
    assert client.post(f"/api/orders/{order.json()['id']}/refund", headers=headers).json()["status"] == "refunded"

    low_stock = client.get("/api/inventory/low-stock", headers=headers).json()
    assert len(low_stock) == 1
    restocked = client.post(f"/api/inventory/{low_stock[0]['id']}/reorder", headers=headers)
    assert restocked.status_code == 200
    assert restocked.json()["quantity_on_hand"] == 12

    assert client.get("/api/analytics/revenue", headers=headers).json()["order_count"] == 2
    assert client.get("/api/analytics/products", headers=headers).json()[0]["name"] == "Demo Headphones"
    assert client.get("/api/analytics/customers", headers=headers).json()["total_customers"] == 1


def test_ai_fallback_workflow_and_decision(client: TestClient):
    headers = auth_headers(client)
    assistant = client.post("/api/ai/assistant", headers=headers, json={"question": "What needs attention?"})
    assert assistant.status_code == 200
    assert assistant.json()["source"] == "local"
    assert "Operations snapshot" in assistant.json()["answer"]

    assert client.post("/api/ai/forecast", headers=headers).json()["confidence"] == 0.7
    trigger = client.post("/api/workflow/trigger", headers=headers)
    assert trigger.status_code == 200
    assert trigger.json()["status"] == "triggered"

    recommendations = client.get("/api/recommendations", headers=headers).json()
    assert len(recommendations) >= 1
    decision = client.post(f"/api/approve/{recommendations[0]['id']}", headers=headers)
    assert decision.status_code == 200
    assert decision.json()["status"] == "approved"
