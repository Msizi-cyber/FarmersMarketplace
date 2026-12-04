import sqlite3

import pytest

from web.app import create_app


@pytest.fixture
def marketplace(tmp_path):
    database = tmp_path / "marketplace-test.db"
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "DATABASE": str(database),
        }
    )
    return app, database


def register(client, username, role):
    client.get("/login")
    with client.session_transaction() as session:
        token = session["_csrf_token"]
    response = client.post(
        "/register-password",
        data={
            "csrf_token": token,
            "username": username,
            "role": role,
            "password": "SecurePass123",
        },
    )
    assert response.status_code == 302
    client.get("/")
    with client.session_transaction() as session:
        return session["_csrf_token"]


def product_id(database):
    with sqlite3.connect(database) as connection:
        row = connection.execute("SELECT id FROM products").fetchone()
    return row[0]


def available_stock(database, item_id):
    with sqlite3.connect(database) as connection:
        row = connection.execute(
            "SELECT quantity FROM products WHERE id = ?", (item_id,)
        ).fetchone()
    return row[0]


def test_farmer_can_publish_and_search_a_listing(marketplace):
    app, database = marketplace
    farmer = app.test_client()
    token = register(farmer, "garden_farmer", "farmer")

    response = farmer.post(
        "/farmer/products/new",
        data={
            "csrf_token": token,
            "name": "Heirloom tomatoes",
            "category": "Vegetables",
            "description": "Locally grown and sun-ripened.",
            "price": "25.50",
            "quantity": "8",
        },
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/farmer/products")
    listing = farmer.get("/?q=tomatoes&category=Vegetables")
    assert listing.status_code == 200
    assert b"Heirloom tomatoes" in listing.data

    buyer = app.test_client()
    register(buyer, "market_buyer", "buyer")
    assert buyer.get("/farmer/products").status_code == 403

    with sqlite3.connect(database) as connection:
        row = connection.execute(
            "SELECT price_cents, quantity FROM products WHERE name = ?",
            ("Heirloom tomatoes",),
        ).fetchone()
    assert row == (2550, 8)


def test_checkout_tracks_order_and_updates_inventory(marketplace):
    app, database = marketplace
    farmer = app.test_client()
    farmer_token = register(farmer, "tomato_farmer", "farmer")
    farmer.post(
        "/farmer/products/new",
        data={
            "csrf_token": farmer_token,
            "name": "Cherry tomatoes",
            "category": "Vegetables",
            "description": "",
            "price": "18.00",
            "quantity": "5",
        },
    )
    item_id = product_id(database)

    buyer = app.test_client()
    buyer_token = register(buyer, "fresh_buyer", "buyer")
    buyer.post(
        f"/cart/add/{item_id}",
        data={"csrf_token": buyer_token, "quantity": "2"},
    )
    checkout = buyer.post("/checkout", data={"csrf_token": buyer_token})
    assert checkout.status_code == 302
    assert checkout.headers["Location"].endswith("/orders")
    assert available_stock(database, item_id) == 3
    assert b"Pending" in buyer.get("/orders").data

    with sqlite3.connect(database) as connection:
        order_id = connection.execute("SELECT id FROM orders").fetchone()[0]
    farmer.post(
        f"/farmer/orders/{order_id}/status",
        data={"csrf_token": farmer_token, "status": "confirmed"},
    )
    assert b"Confirmed" in buyer.get("/orders").data


def test_pending_order_cancellation_restores_stock(marketplace):
    app, database = marketplace
    farmer = app.test_client()
    farmer_token = register(farmer, "stock_farmer", "farmer")
    farmer.post(
        "/farmer/products/new",
        data={
            "csrf_token": farmer_token,
            "name": "Fresh spinach",
            "category": "Vegetables",
            "description": "",
            "price": "12.00",
            "quantity": "4",
        },
    )
    item_id = product_id(database)

    buyer = app.test_client()
    buyer_token = register(buyer, "stock_buyer", "buyer")
    buyer.post(
        f"/cart/add/{item_id}",
        data={"csrf_token": buyer_token, "quantity": "3"},
    )
    buyer.post("/checkout", data={"csrf_token": buyer_token})
    with sqlite3.connect(database) as connection:
        order_id = connection.execute("SELECT id FROM orders").fetchone()[0]

    response = buyer.post(
        f"/orders/{order_id}/cancel", data={"csrf_token": buyer_token}
    )
    assert response.status_code == 302
    assert available_stock(database, item_id) == 4
    assert b"Cancelled" in buyer.get("/orders").data


def test_post_without_csrf_token_is_rejected(marketplace):
    app, _ = marketplace
    response = app.test_client().post(
        "/register-password",
        data={"username": "no_token", "role": "buyer", "password": "SecurePass123"},
    )
    assert response.status_code == 400
