"""
Automated Pytest verification for FarmersMarketplace Dual-Auth (Password Fallback).
"""
import pytest
from flask import Flask
from web.auth_password import password_auth_bp


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_marketplace.db"
    monkeypatch.setattr("web.auth_password._resolve_db_path", lambda: str(db_file))

    app = Flask(__name__)
    app.secret_key = "test-secret-key"
    app.register_blueprint(password_auth_bp)

    @app.route("/")
    def index():
        return "Home Page"

    @app.route("/login")
    def login():
        return "Login Page"

    with app.test_client() as test_client:
        yield test_client


def test_register_and_login_with_password(client):
    resp = client.post(
        "/register-password",
        data={"username": "msizi_farmer", "role": "farmer", "password": "SecurePass123"},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")

    login_resp = client.post(
        "/login-password",
        data={"username": "msizi_farmer", "password": "SecurePass123"},
        follow_redirects=False,
    )
    assert login_resp.status_code == 302
    assert login_resp.headers["Location"].endswith("/")


def test_reject_wrong_password(client):
    client.post(
        "/register-password",
        data={"username": "buyer_one", "role": "buyer", "password": "ValidPassword1"},
    )
    bad_resp = client.post(
        "/login-password",
        data={"username": "buyer_one", "password": "WrongPassword"},
        follow_redirects=False,
    )
    assert bad_resp.status_code == 302
    assert bad_resp.headers["Location"].endswith("/login")
