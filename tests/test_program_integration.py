"""Integration checks for catalog changes across validation, pricing, and saved quotes."""

import pytest
from sqlalchemy import URL, func, select

from backend.nexatech import create_app
from backend.nexatech.data.database import db
from backend.nexatech.data.models import (
    Component, Configuration, ConfigurationItem, Inventory, Quotation,
    QuotationIssuance, QuotationItem,
)
from backend.nexatech.data.seed import seed_catalog


VALIDATE = "/api/configurations/validate?include_stock=1"
PRICE = "/api/configurations/price"
ISSUE = "/api/quotations"


@pytest.fixture
def integration_app(tmp_path):
    uri = URL.create("sqlite", database=str(tmp_path / "integration.sqlite3"))
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": uri,
        "ASSEMBLY_CHARGE_MINOR": 250_000,
    })
    with app.app_context():
        assert seed_catalog() == (30, 30)
    yield app
    with app.app_context():
        db.engine.dispose()


@pytest.fixture
def customer(integration_app):
    return integration_app.test_client()


@pytest.fixture
def build(customer, compatible_skus):
    options = customer.get("/api/components").get_json()["components"]
    ids = {option["sku"]: option["id"] for option in options}
    return {category: ids[sku] for category, sku in compatible_skus.items()}


def assert_build_not_saved(app):
    with app.app_context():
        for model in (Configuration, ConfigurationItem, Quotation, QuotationIssuance, QuotationItem):
            assert db.session.scalar(select(func.count()).select_from(model)) == 0


def test_stale_preview_must_be_reviewed_before_quotation_is_persisted(integration_app, customer, build):
    initial = customer.post(PRICE, json={"selections": build}).get_json()
    assert initial["total_minor"] == 11_595_000
    with integration_app.app_context():
        db.session.get(Component, build["cpu"]).price_minor += 12_345
        db.session.commit()

    response = customer.post(ISSUE, json={"selections": build, "price_version": initial["price_version"]})
    assert response.status_code == 409
    changed = response.get_json()
    assert changed["errors"][0]["code"] == "price_changed"
    assert response.headers.get("Set-Cookie") is None
    current = changed["pricing"]
    assert current["total_minor"] == 11_607_345
    assert current["price_version"] != initial["price_version"]
    assert_build_not_saved(integration_app)

    response = customer.post(ISSUE, json={"selections": build, "price_version": current["price_version"]})
    assert response.status_code == 201
    saved = response.get_json()
    expected = {key: value for key, value in current.items() if key != "price_version"}
    assert saved["pricing"] == expected

    with integration_app.app_context():
        issuance = db.session.scalar(select(QuotationIssuance))
        quotation = issuance.quotation
        assert issuance.reference == saved["reference"]
        assert quotation.currency == expected["currency"] == "KES"
        assert quotation.total_minor == expected["total_minor"]
        assert issuance.assembly_charge_minor == expected["assembly_charge_minor"]
        assert sum(line.unit_price_minor for line in quotation.items) == expected["subtotal_minor"]
        assert {line.component_id: line.unit_price_minor for line in quotation.items} == {
            item["component_id"]: item["unit_price_minor"] for item in expected["items"]
        }
        assert {entry.category: entry.component_id for entry in quotation.configuration.items} == build

    url = saved["quotation_url"]
    assert customer.get(url, headers={"Accept": "application/json"}).get_json() == saved
    assert integration_app.test_client().get(url).status_code == 404


def test_price_version_covers_each_line_even_when_total_stays_the_same(integration_app, customer, build):
    initial = customer.post(PRICE, json={"selections": build}).get_json()
    with integration_app.app_context():
        db.session.get(Component, build["cpu"]).price_minor += 100
        db.session.get(Component, build["gpu"]).price_minor -= 100
        db.session.commit()

    response = customer.post(ISSUE, json={"selections": build, "price_version": initial["price_version"]})

    assert response.status_code == 409
    revised = response.get_json()["pricing"]
    assert revised["total_minor"] == initial["total_minor"]
    assert revised["price_version"] != initial["price_version"]
    assert revised["items"][0]["unit_price_minor"] == initial["items"][0]["unit_price_minor"] + 100
    assert_build_not_saved(integration_app)


@pytest.mark.parametrize(
    ("case", "issue"),
    [
        ("incomplete", "missing_component"),
        ("incompatible", "socket_mismatch"),
        ("unavailable", "out_of_stock"),
    ],
)
def test_failed_validation_blocks_pricing_and_issuance(integration_app, customer, build, case, issue):
    if case == "incomplete":
        build.pop("psu")
    elif case == "incompatible":
        options = customer.get("/api/components?category=cpu").get_json()["components"]
        build["cpu"] = next(part["id"] for part in options if part["sku"] == "CPU-AMD-7600")
    else:
        with integration_app.app_context():
            db.session.get(Inventory, build["gpu"]).quantity_on_hand = 0
            db.session.commit()

    validation_response = customer.post(VALIDATE, json={"selections": build})
    validation = validation_response.get_json()
    assert validation_response.status_code == 200 and not validation["valid"]
    assert [error["code"] for error in validation["errors"]] == [issue]
    if case == "unavailable":
        assert validation["stock"]["gpu"] == 0

    for endpoint in (PRICE, ISSUE):
        response = customer.post(endpoint, json={"selections": build})
        assert response.status_code == 422
        assert response.get_json()["errors"] == validation["errors"]
    assert_build_not_saved(integration_app)


def test_validation_stock_reports_restock_and_old_api_shape_is_preserved(integration_app, customer, build):
    with integration_app.app_context():
        inventory = db.session.get(Inventory, build["gpu"])
        inventory.quantity_on_hand = 0
        db.session.commit()
    empty = customer.post(VALIDATE, json={"selections": build}).get_json()
    assert empty["stock"]["gpu"] == 0 and not empty["valid"]

    with integration_app.app_context():
        db.session.get(Inventory, build["gpu"]).quantity_on_hand = 3
        db.session.commit()
    restocked = customer.post(VALIDATE, json={"selections": build}).get_json()
    assert restocked["stock"]["gpu"] == 3 and restocked["valid"]
    old_response = customer.post("/api/configurations/validate", json={"selections": build}).get_json()
    assert old_response == {key: value for key, value in restocked.items() if key != "stock"}


@pytest.mark.parametrize("version", [None, 42, "invalid"])
def test_malformed_price_version_is_rejected_without_saving(integration_app, customer, build, version):
    response = customer.post(ISSUE, json={"selections": build, "price_version": version})

    assert response.status_code == 400
    assert response.get_json()["errors"][0]["code"] == "invalid_price_version"
    assert_build_not_saved(integration_app)


def test_catalog_preview_and_saved_quote_display_full_width_minor_units(integration_app, customer, build):
    with integration_app.app_context():
        db.session.get(Component, build["cpu"]).price_minor = 9_007_199_254_740_993
        db.session.commit()

    components = customer.get("/api/components?category=cpu").get_json()["components"]
    cpu = next(part for part in components if part["id"] == build["cpu"])
    assert cpu["price_minor"] == 9_007_199_254_740_993
    assert cpu["price_display"] == "KSh 90,071,992,547,409.93"

    preview = customer.post(PRICE, json={"selections": build}).get_json()
    assert preview["total_minor"] == 9_007_199_264_285_993
    assert preview["items"][0]["price_display"] == cpu["price_display"]
    assert preview["display"]["total"] == "KSh 90,071,992,642,859.93"

    response = customer.post(ISSUE, json={"selections": build, "price_version": preview["price_version"]})
    assert response.status_code == 201
    stored = response.get_json()
    assert stored["pricing"] == {key: value for key, value in preview.items() if key != "price_version"}
    assert preview["display"]["total"].encode() in customer.get(stored["quotation_url"]).data
