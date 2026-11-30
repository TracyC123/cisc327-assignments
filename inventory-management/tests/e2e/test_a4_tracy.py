from uuid import uuid4 
from playwright.sync_api import Page, expect
BASE_URL = "http://127.0.0.1:5000"

# Success: register a supplier and verify that their information appears on the registered supplier list
def test_register_supplier_success(page: Page):
    # Open the supplier page
    page.goto(f"{BASE_URL}/ui/suppliers")

    # Use a unique name so previous test runs don't cause test failed
    supplier_name = f"Test Supplier {uuid4().hex[:8]}"
    supplier_email = f"{supplier_name.replace(' ', '_')}@example.com"

    page.locator('input[name="name"]').fill(supplier_name)
    page.locator('input[name="contact_email"]').fill(supplier_email)

    page.get_by_role("button", name="Add Supplier").click()

    # Find the specific supplier row
    supplier_row = page.locator("table tr").filter(
        has_text=supplier_name
    )

    # Verify the supplier is registered exactly once
    expect(supplier_row).to_have_count(1)
    expect(supplier_row).to_contain_text(supplier_name)
    expect(supplier_row).to_contain_text(supplier_email)


# Boundary: Missing required supplier information (name) and verify an appropriate error message is displayed
def test_register_supplier_missing_name(page: Page):
    # Open the supplier page
    page.goto(f"{BASE_URL}/ui/suppliers")

    # Fill in the email, but leave the required name field empty
    page.locator('input[name="contact_email"]').fill("missing_name@example.com")

    # Attempt to submit the form
    page.get_by_role("button", name="Add Supplier").click()

    # Verify that browser validation prevents submission
    name_input = page.locator('input[name="name"]')

    assert name_input.evaluate("(element) => element.validity.valueMissing")
    assert name_input.evaluate("(element) => element.validationMessage") != ""

    # Verify that the name field is still empty
    expect(name_input).to_have_value("")
