"""
Demo storefront application — the system under test for VisualTest.

This is a small, deliberately simple Flask app with five pages
(home, product listing, product detail, login, dashboard). It exists
purely to give the visual regression framework something real to
screenshot, diff and report on.

A single query parameter, ``?variant=``, lets the same running process
serve controlled visual variations of a page on demand, which is how
the test scenarios in tests/test_visual_regression.py exercise each
kind of detectable change (text, color, missing element, layout
shift) without needing multiple deployments or a restart.

Every page also renders a small "dynamic" footer strip containing the
server's current time. This is intentionally always-different between
two captures of the same page, seconds apart, and is what the
ignore-region tests are built to exclude from comparison.
"""

from __future__ import annotations

import datetime as _dt
import random

from flask import Flask, abort, render_template, request

app = Flask(__name__, static_folder="static", template_folder="templates")

# ---------------------------------------------------------------------------
# Static demo data — kept in-memory and tiny on purpose; this app has no
# database and no real persistence. It only needs to render consistently.
# ---------------------------------------------------------------------------

PRODUCTS = [
    {"id": 1, "name": "Aurora Desk Lamp", "price": 42.00, "category": "Home", "color": "#f2b134"},
    {"id": 2, "name": "Nimbus Backpack", "price": 68.50, "category": "Bags", "color": "#3b7dd8"},
    {"id": 3, "name": "Cedar Pour-Over Kit", "price": 29.00, "category": "Kitchen", "color": "#8a5a44"},
    {"id": 4, "name": "Quartz Desk Mat", "price": 19.00, "category": "Home", "color": "#6ba292"},
    {
        "id": 5,
        "name": "Halo Bluetooth Speaker",
        "price": 54.00,
        "category": "Electronics",
        "color": "#d1495b",
    },
    {"id": 6, "name": "Terra Ceramic Mug Set", "price": 24.00, "category": "Kitchen", "color": "#9c6644"},
]

DASHBOARD_STATS = [
    {"id": "revenue", "label": "Monthly Revenue", "value": "$18,420", "delta": "+12.4%"},
    {"id": "orders", "label": "Orders", "value": "1,284", "delta": "+4.1%"},
    {"id": "visitors", "label": "Visitors", "value": "9,732", "delta": "-1.8%"},
    {"id": "conversion", "label": "Conversion Rate", "value": "3.2%", "delta": "+0.3%"},
]

ACTIVITY = [
    "Order #10231 shipped to Lahore",
    "New signup: a.khan@example.com",
    "Order #10229 marked as delivered",
    "Refund issued for order #10211",
    "Inventory low: Nimbus Backpack",
]

VALID_VARIANTS = {"baseline", "text_change", "color_change", "missing_element", "layout_shift"}


def _variant() -> str:
    """Read the ``variant`` query parameter, defaulting to 'baseline'.

    Any value outside VALID_VARIANTS is treated as 'baseline' so a typo
    in a test never silently renders a broken page.
    """
    value = request.args.get("variant", "baseline")
    return value if value in VALID_VARIANTS else "baseline"


def _server_time() -> str:
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _visitor_count() -> int:
    # Intentionally random on every render — another "dynamic" signal,
    # alongside the timestamp, that a real visual-diff tool must be able
    # to ignore via a configured region rather than by accident.
    return random.randint(100, 999)


@app.context_processor
def inject_footer_context():
    return {"server_time": _server_time(), "visitor_count": _visitor_count(), "year": _dt.datetime.now().year}


@app.route("/")
def home():
    variant = _variant()
    hero_heading = "Thoughtfully made, for everyday use"
    if variant == "text_change":
        hero_heading = "Everything you need, delivered fast"
    return render_template(
        "home.html",
        variant=variant,
        hero_heading=hero_heading,
        featured=PRODUCTS[:3],
    )


@app.route("/products")
def products():
    variant = _variant()
    return render_template("products.html", variant=variant, products=PRODUCTS)


@app.route("/products/<int:product_id>")
def product_detail(product_id: int):
    variant = _variant()
    product = next((p for p in PRODUCTS if p["id"] == product_id), None)
    if product is None:
        abort(404)
    return render_template("product_detail.html", variant=variant, product=product)


@app.route("/login")
def login():
    variant = _variant()
    return render_template("login.html", variant=variant)


@app.route("/dashboard")
def dashboard():
    variant = _variant()
    stats = DASHBOARD_STATS
    if variant == "missing_element":
        # Drop one widget entirely — simulates a regressed/removed
        # component rather than a change in its content.
        stats = [s for s in DASHBOARD_STATS if s["id"] != "revenue"]
    return render_template("dashboard.html", variant=variant, stats=stats, activity=ACTIVITY)


@app.route("/healthz")
def healthz():
    return {"status": "ok"}


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5055, debug=False)
