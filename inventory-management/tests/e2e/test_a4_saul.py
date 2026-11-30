# ============================================================
#  Test cases for e2e Functionality
#  Runs against an already-running server (see conftest.py base_url).
# ============================================================
import base64
import os
import re
import uuid

import pytest
from playwright.sync_api import Page, expect


@pytest.fixture(scope="session")
def base_url(pytestconfig):
    """URL of the running app.

    Precedence: --base-url CLI flag, then the BASE_URL env var, then localhost.
    pytest-playwright uses this so page.goto() accepts relative paths.
    """
    return (
        pytestconfig.getoption("base_url")
        or os.environ.get("BASE_URL")
        or "http://127.0.0.1:5000"
    )


@pytest.fixture
def api(playwright, base_url):
    """Playwright API request context logged in as ADMIN via HTTP Basic auth."""
    token = base64.b64encode(b"ADMIN:123").decode()
    context = playwright.request.new_context(
        base_url=base_url,
        extra_http_headers={"Authorization": f"Basic {token}"},
    )
    yield context
    context.dispose()


def test_create_valid_transaction_through_ui(page: Page, api):
    # Unique values so the test can run repeatedly against the same server
    tag = uuid.uuid4().hex[:8]

    # --- Arrange: create a supplier through the API and verify it ---
    resp = api.post(
        "/suppliers",
        data={"name": f"Acme Supply {tag}", "contact_email": f"acme-{tag}@example.com"},
    )
    assert resp.status == 201
    supplier = resp.json()
    assert supplier["name"] == f"Acme Supply {tag}"
    assert supplier["contact_email"] == f"acme-{tag}@example.com"

    resp = api.get(f"/suppliers/{supplier['id']}")
    assert resp.ok
    assert resp.json() == supplier

    # --- Arrange: create a product through the API and verify it ---
    resp = api.post(
        "/products",
        data={
            "name": f"Widget {tag}",
            "sku": f"WID-{tag}",
            "unit_price": 2.5,
            "quantity_on_hand": 10,
            "threshold": 2,
            "supplier_id": supplier["id"],
        },
    )
    assert resp.status == 201
    product = resp.json()
    assert product["name"] == f"Widget {tag}"
    assert product["sku"] == f"WID-{tag}"
    assert product["quantity_on_hand"] == 10
    assert product["supplier_id"] == supplier["id"]

    resp = api.get(f"/products/{product['id']}")
    assert resp.ok
    assert resp.json() == product

    # --- Act: record an IN transaction through the web UI ---
    page.goto("/ui/transactions")
    expect(page.get_by_role("heading", name="Transactions")).to_be_visible()

    page.get_by_label("Product ID").fill(str(product["id"]))
    page.get_by_label("Type").select_option("IN")
    page.get_by_label("Quantity").fill("5")
    page.get_by_label("Supplier ID").fill(str(supplier["id"]))
    page.get_by_role("button", name="Record").click()
    expect(page).to_have_url(re.compile(r"/ui/transactions$"))

    # --- Assert: the API sees exactly one transaction for this new product ---
    resp = api.get("/transactions", params={"product_id": product["id"]})
    assert resp.ok
    transactions = resp.json()
    assert len(transactions) == 1
    tx = transactions[0]
    assert tx["product_id"] == product["id"]
    assert tx["supplier_id"] == supplier["id"]
    assert tx["type"] == "IN"
    assert tx["quantity"] == 5

    resp = api.get(f"/products/{product['id']}")
    assert resp.json()["quantity_on_hand"] == 15

    # --- Assert: the UI table shows that transaction ---
    row = page.locator("table tr").filter(
        has=page.locator("td:first-child", has_text=re.compile(rf"^{tx['id']}$"))
    )
    expect(row.locator("td")).to_have_text(
        [str(tx["id"]), str(product["id"]), str(supplier["id"]), "IN", "5", re.compile(r".+")]
    )


def test_invalid_transactions_through_ui_are_rejected(page: Page, api):
    tag = uuid.uuid4().hex[:8]

    # --- Arrange: create a supplier through the API and verify it ---
    resp = api.post(
        "/suppliers",
        data={"name": f"Bad Tx Supply {tag}", "contact_email": f"badtx-{tag}@example.com"},
    )
    assert resp.status == 201
    supplier = resp.json()
    assert api.get(f"/suppliers/{supplier['id']}").json() == supplier

    # --- Arrange: create a product with 10 in stock and verify it ---
    resp = api.post(
        "/products",
        data={
            "name": f"Gadget {tag}",
            "sku": f"GAD-{tag}",
            "unit_price": 4.0,
            "quantity_on_hand": 10,
            "threshold": 2,
            "supplier_id": supplier["id"],
        },
    )
    assert resp.status == 201
    product = resp.json()
    assert api.get(f"/products/{product['id']}").json() == product

    # IDs guaranteed not to exist: past the highest ID currently on the server
    missing_product_id = max(p["id"] for p in api.get("/products").json()) + 1000
    missing_supplier_id = max(s["id"] for s in api.get("/suppliers").json()) + 1000

    # Each case gets one thing wrong; everything else is valid
    cases = [
        {
            "name": "invalid product ID",
            "product_id": missing_product_id,
            "type": "IN",
            "quantity": 5,
            "supplier_id": supplier["id"],
        },
        {
            "name": "OUT more than in stock",
            "product_id": product["id"],
            "type": "OUT",
            "quantity": product["quantity_on_hand"] + 1,
            "supplier_id": supplier["id"],
        },
        {
            "name": "invalid supplier ID",
            "product_id": product["id"],
            "type": "IN",
            "quantity": 5,
            "supplier_id": missing_supplier_id,
        },
    ]

    failures = []
    for case in cases:
        # Snapshot state before the attempt
        tx_count_before = len(api.get("/transactions").json())
        stock_before = api.get(f"/products/{product['id']}").json()["quantity_on_hand"]

        # --- Act: submit the bad transaction through the web form ---
        page.goto("/ui/transactions")
        page.get_by_label("Product ID").fill(str(case["product_id"]))
        page.get_by_label("Type").select_option(case["type"])
        page.get_by_label("Quantity").fill(str(case["quantity"]))
        page.get_by_label("Supplier ID").fill(str(case["supplier_id"]))
        page.get_by_role("button", name="Record").click()
        expect(page).to_have_url(re.compile(r"/ui/transactions$"))

        # --- Assert: no transaction recorded and stock unchanged ---
        tx_count_after = len(api.get("/transactions").json())
        stock_after = api.get(f"/products/{product['id']}").json()["quantity_on_hand"]

        if tx_count_after != tx_count_before:
            failures.append(
                f"{case['name']}: transaction was recorded "
                f"({tx_count_before} -> {tx_count_after} transactions)"
            )
        if stock_after != stock_before:
            failures.append(
                f"{case['name']}: stock changed ({stock_before} -> {stock_after})"
            )

    # Report every failing case, not just the first
    assert not failures, "Invalid transactions were accepted:\n" + "\n".join(failures)
