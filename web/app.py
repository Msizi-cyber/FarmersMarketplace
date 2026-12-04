import hmac
import os
import secrets
import sqlite3
from decimal import Decimal, InvalidOperation
from functools import wraps
from typing import Callable

from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from web.auth_password import password_auth_bp
from web.database import close_db, get_db, init_db


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32),
        DATABASE=os.path.join(app.instance_path, "marketplace.db"),
        CSRF_ENABLED=True,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("FLASK_SESSION_COOKIE_SECURE", "").lower()
        in {"1", "true", "yes"},
    )
    if test_config:
        app.config.update(test_config)

    os.makedirs(app.instance_path, exist_ok=True)
    app.teardown_appcontext(close_db)
    app.register_blueprint(password_auth_bp)

    @app.before_request
    def protect_post_requests() -> None:
        if not app.config["CSRF_ENABLED"] or request.method != "POST":
            return
        expected = session.get("_csrf_token", "")
        supplied = request.form.get("csrf_token", "")
        if not expected or not supplied or not hmac.compare_digest(expected, supplied):
            abort(400, description="The form expired or was invalid. Please try again.")

    @app.context_processor
    def template_helpers() -> dict[str, Callable[[], str]]:
        def csrf_token() -> str:
            token = session.get("_csrf_token")
            if token is None:
                token = secrets.token_urlsafe(32)
                session["_csrf_token"] = token
            return token

        return {"csrf_token": csrf_token}

    @app.template_filter("money")
    def format_money(amount_cents: int) -> str:
        return f"R {amount_cents / 100:,.2f}"

    with app.app_context():
        init_db()

    def login_required(view: Callable) -> Callable:
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                flash("Please sign in to continue.", "error")
                return redirect(url_for("login"))
            return view(*args, **kwargs)

        return wrapped

    def role_required(role: str) -> Callable:
        def decorate(view: Callable) -> Callable:
            @wraps(view)
            @login_required
            def wrapped(*args, **kwargs):
                if session.get("role") != role:
                    abort(403)
                return view(*args, **kwargs)

            return wrapped

        return decorate

    def product_form_values() -> tuple[dict[str, object] | None, str | None]:
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        raw_price = request.form.get("price", "").strip()
        raw_quantity = request.form.get("quantity", "").strip()

        if not name or len(name) > 100:
            return None, "Product name is required and must be 100 characters or fewer."
        if not category or len(category) > 40:
            return None, "Category is required and must be 40 characters or fewer."
        if len(description) > 2000:
            return None, "Description must be 2,000 characters or fewer."

        try:
            price = Decimal(raw_price)
            quantity = int(raw_quantity)
        except (InvalidOperation, ValueError):
            return None, "Enter a valid price and whole-number stock quantity."
        if (
            not price.is_finite()
            or price <= 0
            or price > Decimal("99999999.99")
            or price * 100 != (price * 100).to_integral_value()
        ):
            return None, "Price must be a positive amount with no more than two decimal places."
        if quantity < 0 or quantity > 100000:
            return None, "Stock quantity must be between 0 and 100,000."

        return {
            "name": name,
            "category": category,
            "description": description,
            "price_cents": int(price * 100),
            "quantity": quantity,
        }, None

    def order_summaries(orders: list[sqlite3.Row]) -> list[dict[str, object]]:
        db = get_db()
        summaries = []
        for order in orders:
            items = db.execute(
                """
                SELECT product_name, unit_price_cents, quantity
                FROM order_items WHERE order_id = ? ORDER BY id
                """,
                (order["id"],),
            ).fetchall()
            summaries.append(
                {
                    "order": order,
                    "items": items,
                    "total_cents": sum(
                        item["unit_price_cents"] * item["quantity"] for item in items
                    ),
                }
            )
        return summaries

    @app.get("/")
    def index():
        search = request.args.get("q", "").strip()[:100]
        category = request.args.get("category", "").strip()[:40]
        clauses = ["p.active = 1", "p.quantity > 0"]
        params: list[object] = []
        if search:
            pattern = f"%{search}%"
            clauses.append("(p.name LIKE ? OR p.description LIKE ? OR p.category LIKE ?)")
            params.extend((pattern, pattern, pattern))
        if category:
            clauses.append("p.category = ?")
            params.append(category)
        products = get_db().execute(
            f"""
            SELECT p.*, u.username AS farmer_name
            FROM products p JOIN users u ON u.id = p.farmer_id
            WHERE {" AND ".join(clauses)}
            ORDER BY p.created_at DESC, p.id DESC
            """,
            params,
        ).fetchall()
        categories = get_db().execute(
            """
            SELECT DISTINCT category FROM products
            WHERE active = 1 AND quantity > 0 ORDER BY category COLLATE NOCASE
            """
        ).fetchall()
        return render_template(
            "index.html",
            products=products,
            categories=categories,
            search=search,
            selected_category=category,
        )

    @app.get("/login")
    def login():
        if session.get("user_id"):
            return redirect(url_for("index"))
        return render_template("login.html")

    @app.post("/logout")
    def logout():
        session.clear()
        flash("You have been signed out.", "success")
        return redirect(url_for("index"))

    @app.get("/products/<int:product_id>")
    def product_detail(product_id: int):
        product = get_db().execute(
            """
            SELECT p.*, u.username AS farmer_name
            FROM products p JOIN users u ON u.id = p.farmer_id
            WHERE p.id = ? AND p.active = 1
            """,
            (product_id,),
        ).fetchone()
        if product is None:
            abort(404)
        return render_template("product_detail.html", product=product)

    @app.get("/farmer/products")
    @role_required("farmer")
    def farmer_products():
        products = get_db().execute(
            "SELECT * FROM products WHERE farmer_id = ? ORDER BY created_at DESC, id DESC",
            (session["user_id"],),
        ).fetchall()
        return render_template("farmer_products.html", products=products)

    @app.route("/farmer/products/new", methods=["GET", "POST"])
    @role_required("farmer")
    def farmer_product_new():
        if request.method == "POST":
            values, error = product_form_values()
            if error:
                flash(error, "error")
                return render_template("product_form.html", product=None), 400
            db = get_db()
            db.execute(
                """
                INSERT INTO products
                    (farmer_id, name, description, category, price_cents, quantity)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    session["user_id"],
                    values["name"],
                    values["description"],
                    values["category"],
                    values["price_cents"],
                    values["quantity"],
                ),
            )
            db.commit()
            flash("Your product is now listed.", "success")
            return redirect(url_for("farmer_products"))
        return render_template("product_form.html", product=None)

    @app.route("/farmer/products/<int:product_id>/edit", methods=["GET", "POST"])
    @role_required("farmer")
    def farmer_product_edit(product_id: int):
        db = get_db()
        product = db.execute(
            "SELECT * FROM products WHERE id = ? AND farmer_id = ?",
            (product_id, session["user_id"]),
        ).fetchone()
        if product is None:
            abort(404)
        if request.method == "POST":
            values, error = product_form_values()
            if error:
                flash(error, "error")
                return render_template("product_form.html", product=product), 400
            db.execute(
                """
                UPDATE products SET name = ?, description = ?, category = ?,
                    price_cents = ?, quantity = ? WHERE id = ? AND farmer_id = ?
                """,
                (
                    values["name"],
                    values["description"],
                    values["category"],
                    values["price_cents"],
                    values["quantity"],
                    product_id,
                    session["user_id"],
                ),
            )
            db.commit()
            flash("Product details updated.", "success")
            return redirect(url_for("farmer_products"))
        return render_template("product_form.html", product=product)

    @app.post("/farmer/products/<int:product_id>/archive")
    @role_required("farmer")
    def farmer_product_archive(product_id: int):
        db = get_db()
        result = db.execute(
            "UPDATE products SET active = 0 WHERE id = ? AND farmer_id = ?",
            (product_id, session["user_id"]),
        )
        if result.rowcount == 0:
            abort(404)
        db.commit()
        flash("Product removed from the public catalog.", "success")
        return redirect(url_for("farmer_products"))

    @app.get("/cart")
    @role_required("buyer")
    def cart():
        items = get_db().execute(
            """
            SELECT ci.product_id, ci.quantity AS cart_quantity, p.name,
                p.price_cents, p.quantity AS stock, p.active,
                u.username AS farmer_name
            FROM cart_items ci
            JOIN products p ON p.id = ci.product_id
            JOIN users u ON u.id = p.farmer_id
            WHERE ci.user_id = ? ORDER BY p.name COLLATE NOCASE
            """,
            (session["user_id"],),
        ).fetchall()
        total_cents = sum(
            item["price_cents"] * item["cart_quantity"]
            for item in items
            if item["active"]
        )
        cart_ready = all(
            item["active"] and item["cart_quantity"] <= item["stock"] for item in items
        )
        return render_template(
            "cart.html",
            items=items,
            total_cents=total_cents,
            cart_ready=cart_ready,
        )

    @app.post("/cart/add/<int:product_id>")
    @role_required("buyer")
    def cart_add(product_id: int):
        try:
            quantity = int(request.form.get("quantity", "1"))
        except ValueError:
            flash("Enter a whole-number quantity.", "error")
            return redirect(url_for("product_detail", product_id=product_id))
        if quantity < 1:
            flash("Quantity must be at least one.", "error")
            return redirect(url_for("product_detail", product_id=product_id))

        db = get_db()
        product = db.execute(
            "SELECT id, quantity FROM products WHERE id = ? AND active = 1",
            (product_id,),
        ).fetchone()
        if product is None:
            abort(404)
        current = db.execute(
            "SELECT quantity FROM cart_items WHERE user_id = ? AND product_id = ?",
            (session["user_id"], product_id),
        ).fetchone()
        existing_quantity = current["quantity"] if current else 0
        if existing_quantity + quantity > product["quantity"]:
            flash("There is not enough stock for that quantity.", "error")
            return redirect(url_for("product_detail", product_id=product_id))
        db.execute(
            """
            INSERT INTO cart_items (user_id, product_id, quantity) VALUES (?, ?, ?)
            ON CONFLICT(user_id, product_id)
            DO UPDATE SET quantity = excluded.quantity
            """,
            (session["user_id"], product_id, existing_quantity + quantity),
        )
        db.commit()
        flash("Added to your cart.", "success")
        return redirect(url_for("cart"))

    @app.post("/cart/update/<int:product_id>")
    @role_required("buyer")
    def cart_update(product_id: int):
        try:
            quantity = int(request.form.get("quantity", "0"))
        except ValueError:
            flash("Enter a whole-number quantity.", "error")
            return redirect(url_for("cart"))
        db = get_db()
        item = db.execute(
            """
            SELECT p.quantity, p.active FROM cart_items ci
            JOIN products p ON p.id = ci.product_id
            WHERE ci.user_id = ? AND ci.product_id = ?
            """,
            (session["user_id"], product_id),
        ).fetchone()
        if item is None:
            abort(404)
        if quantity < 1 or quantity > item["quantity"] or not item["active"]:
            flash("Choose a quantity between one and the available stock.", "error")
            return redirect(url_for("cart"))
        db.execute(
            "UPDATE cart_items SET quantity = ? WHERE user_id = ? AND product_id = ?",
            (quantity, session["user_id"], product_id),
        )
        db.commit()
        return redirect(url_for("cart"))

    @app.post("/cart/remove/<int:product_id>")
    @role_required("buyer")
    def cart_remove(product_id: int):
        db = get_db()
        db.execute(
            "DELETE FROM cart_items WHERE user_id = ? AND product_id = ?",
            (session["user_id"], product_id),
        )
        db.commit()
        flash("Item removed from your cart.", "success")
        return redirect(url_for("cart"))

    @app.post("/checkout")
    @role_required("buyer")
    def checkout():
        db = get_db()
        db.execute("BEGIN IMMEDIATE")
        items = db.execute(
            """
            SELECT ci.product_id, ci.quantity, p.name, p.price_cents,
                p.quantity AS stock, p.active, p.farmer_id
            FROM cart_items ci JOIN products p ON p.id = ci.product_id
            WHERE ci.user_id = ?
            """,
            (session["user_id"],),
        ).fetchall()
        if not items:
            db.rollback()
            flash("Your cart is empty.", "error")
            return redirect(url_for("cart"))
        if any(not item["active"] or item["quantity"] > item["stock"] for item in items):
            db.rollback()
            flash("Some cart items are unavailable or out of stock. Update your cart.", "error")
            return redirect(url_for("cart"))

        orders_by_farmer: dict[int, int] = {}
        for item in items:
            farmer_id = item["farmer_id"]
            if farmer_id not in orders_by_farmer:
                cursor = db.execute(
                    "INSERT INTO orders (buyer_id, farmer_id) VALUES (?, ?)",
                    (session["user_id"], farmer_id),
                )
                orders_by_farmer[farmer_id] = cursor.lastrowid
            changed = db.execute(
                """
                UPDATE products SET quantity = quantity - ?
                WHERE id = ? AND active = 1 AND quantity >= ?
                """,
                (item["quantity"], item["product_id"], item["quantity"]),
            )
            if changed.rowcount != 1:
                db.rollback()
                flash("Stock changed while checking out. Please review your cart.", "error")
                return redirect(url_for("cart"))
            db.execute(
                """
                INSERT INTO order_items
                    (order_id, product_id, product_name, unit_price_cents, quantity)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    orders_by_farmer[farmer_id],
                    item["product_id"],
                    item["name"],
                    item["price_cents"],
                    item["quantity"],
                ),
            )
        db.execute("DELETE FROM cart_items WHERE user_id = ?", (session["user_id"],))
        db.commit()
        flash("Order placed. The farmer will update its status here.", "success")
        return redirect(url_for("orders"))

    @app.get("/orders")
    @role_required("buyer")
    def orders():
        buyer_orders = get_db().execute(
            """
            SELECT o.*, u.username AS farmer_name
            FROM orders o JOIN users u ON u.id = o.farmer_id
            WHERE o.buyer_id = ? ORDER BY o.created_at DESC, o.id DESC
            """,
            (session["user_id"],),
        ).fetchall()
        return render_template("orders.html", orders=order_summaries(buyer_orders))

    @app.post("/orders/<int:order_id>/cancel")
    @role_required("buyer")
    def order_cancel(order_id: int):
        db = get_db()
        db.execute("BEGIN IMMEDIATE")
        order = db.execute(
            "SELECT status FROM orders WHERE id = ? AND buyer_id = ?",
            (order_id, session["user_id"]),
        ).fetchone()
        if order is None:
            db.rollback()
            abort(404)
        if order["status"] != "pending":
            db.rollback()
            flash("Only pending orders can be cancelled by the buyer.", "error")
            return redirect(url_for("orders"))
        items = db.execute(
            "SELECT product_id, quantity FROM order_items WHERE order_id = ?",
            (order_id,),
        ).fetchall()
        for item in items:
            if item["product_id"] is not None:
                db.execute(
                    "UPDATE products SET quantity = quantity + ? WHERE id = ?",
                    (item["quantity"], item["product_id"]),
                )
        db.execute("UPDATE orders SET status = 'cancelled' WHERE id = ?", (order_id,))
        db.commit()
        flash("Order cancelled and stock returned to the farmer.", "success")
        return redirect(url_for("orders"))

    @app.get("/farmer/orders")
    @role_required("farmer")
    def farmer_orders():
        farmer_order_rows = get_db().execute(
            """
            SELECT o.*, u.username AS buyer_name
            FROM orders o JOIN users u ON u.id = o.buyer_id
            WHERE o.farmer_id = ? ORDER BY o.created_at DESC, o.id DESC
            """,
            (session["user_id"],),
        ).fetchall()
        return render_template("farmer_orders.html", orders=order_summaries(farmer_order_rows))

    @app.post("/farmer/orders/<int:order_id>/status")
    @role_required("farmer")
    def farmer_order_status(order_id: int):
        target = request.form.get("status", "")
        db = get_db()
        db.execute("BEGIN IMMEDIATE")
        order = db.execute(
            "SELECT status FROM orders WHERE id = ? AND farmer_id = ?",
            (order_id, session["user_id"]),
        ).fetchone()
        if order is None:
            db.rollback()
            abort(404)
        transitions = {
            "pending": {"confirmed", "cancelled"},
            "confirmed": {"completed", "cancelled"},
        }
        if target not in transitions.get(order["status"], set()):
            db.rollback()
            flash("That order status change is not allowed.", "error")
            return redirect(url_for("farmer_orders"))
        if target == "cancelled":
            items = db.execute(
                "SELECT product_id, quantity FROM order_items WHERE order_id = ?",
                (order_id,),
            ).fetchall()
            for item in items:
                if item["product_id"] is not None:
                    db.execute(
                        "UPDATE products SET quantity = quantity + ? WHERE id = ?",
                        (item["quantity"], item["product_id"]),
                    )
        db.execute("UPDATE orders SET status = ? WHERE id = ?", (target, order_id))
        db.commit()
        flash(f"Order marked {target}.", "success")
        return redirect(url_for("farmer_orders"))

    @app.errorhandler(400)
    def bad_request(error):
        return render_template("error.html", code=400, message=error.description), 400

    @app.errorhandler(403)
    def forbidden(error):
        return render_template(
            "error.html",
            code=error.code,
            message="You do not have permission to view this page.",
        ), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template(
            "error.html",
            code=error.code,
            message="The page or item you requested was not found.",
        ), 404

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")))
