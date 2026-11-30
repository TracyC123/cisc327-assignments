# CISC 327 – Inventory Management System: Test Suite

## The App

The **Inventory Management System (IMS)** in [`inventory-management/`](inventory-management/) is a small Flask app for tracking **products**, **suppliers**, **stock transactions** (stock coming IN or going OUT) and **purchase orders**. It has two parts:

- a **JSON REST API**, which needs HTTP Basic login (built-in admin account: `ADMIN` / `123`)
- a basic **web UI** at `/`, `/ui/products`, `/ui/suppliers` and `/ui/transactions`, which needs no login

All data is kept in memory and is reset every time the app restarts. See [`inventory-management/README.md`](inventory-management/README.md) for the full list of endpoints.

## Running the Tests

```bash
cd inventory-management
pip install -r requirements.txt

# Unit / integration tests (Flask test client, no server needed)
pytest --ignore=tests/e2e --cov=app

# End-to-end tests (Playwright) need the app running first
playwright install chromium

open -a Docker
docker build -t ims . && docker run -p 5000:5000 ims
python -m pytest tests/e2e
```

NOTE: In-memory data does not persist after the container stops. 

On every push and PR, GitHub Actions ([`.github/workflows/tests.yml`](.github/workflows/tests.yml)) runs the unit tests and **fails the build if coverage is below 90%**.

## Test Files

| File | Focus |
|---|---|
| `tests/conftest.py` | Shared `client` fixture: a fresh app and an empty store for every test, logged in as ADMIN |
| `tests/test_saul.py` | **Products, transactions and accounts/authentication.** Create, read, update and delete for products, with invalid payloads rejected. Recording IN/OUT transactions, rejecting invalid ones and filtering them by product or supplier. Creating accounts, filtering them by permission, changing passwords and deleting accounts. The ADMIN account cannot be changed. Each account is limited to its own permissions, bad logins get 401 or 403, and the web UI needs no login. |
| `tests/test_tracy.py` | **Suppliers and low-stock notifications.** Supplier CRUD, plus products with a `threshold` and `supplier_id`. Notifications go out only when an OUT transaction drops stock *below* the threshold: not when stock stays above or exactly at it, not for IN transactions, and not when the product has no valid supplier. Overselling is rejected. |
| `tests/test_a3_saul.py` | **Coverage and failure handling (A3).** A failed notification still completes the transaction. Purchase order defaults, creation, unknown supplier or product, lookup and receiving. 404s for missing products and invalid transaction input. |
| `tests/test_a3_tracy.py` | **Coverage and failure handling (A3).** Sending notifications, getting and updating suppliers, linking suppliers to products, and the web UI pages (listing, adding and deleting on the products, suppliers and transactions pages). |
| `tests/e2e/test_a4_saul.py` | **Playwright E2E (A4).** Records a valid transaction through the browser UI and checks the change through the API. Also checks that invalid transactions entered in the UI are rejected and stock is not changed. |
| `tests/e2e/test_a4_tracy.py` | **Playwright E2E (A4).** Registers a supplier through the UI and checks it appears exactly once. A supplier with a missing name shows an error. |

The test files mostly use reusable lists of valid and invalid test data and small helper functions (`create_supplier`, `create_product`, `create_transaction`, …), so each test reads as a short scenario.

### Current Results

```
58 passed, 1 xfailed   —   coverage 98% (453 statements, 7 missed)
```

The single **xfail** is a known bug that we chose to document rather than fix. Receiving a purchase order records an IN transaction but never increases the product's `quantity_on_hand`. The test is marked `strict=True`, so the suite will flag it as soon as the bug is fixed.

## Base Version vs. Where We Leave It

| | Base version (starter code) | Final version |
|---|---|---|
| **Tests** | 2 example tests in `test_examples.py` | 59 unit/integration tests + 4 Playwright E2E tests across 6 test files |
| **Coverage** | Not measured | 98%, and CI fails below 90% |
| **CI** | None | GitHub Actions runs the suite on every push and PR |
| **Authentication** | None; every endpoint was open | HTTP Basic auth with per-resource `read`/`write` permissions, a protected ADMIN account and a full `/accounts` API |
| **Products** | name, SKU, price, quantity | Also have a low-stock `threshold` and a linked `supplier_id`, which can be set in the UI too |
| **Low-stock alerts** | None | `notification_service.py` notifies the supplier when stock drops below the threshold. If the notification fails, the transaction still goes through. |
| **Deployment** | Run locally only | `Dockerfile` for a containerized run (used for E2E testing) |
| **Known issues** | Untested | Purchase-order stock bug documented with a strict xfail test |

