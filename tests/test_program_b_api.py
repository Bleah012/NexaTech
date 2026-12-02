"""Program B tests using Flask and isolated SQLite databases."""

from hashlib import sha256

import pytest
from sqlalchemy import func, inspect, select

from backend.nexatech import create_app
from backend.nexatech.data import quotation_queries
from backend.nexatech.data.database import db
from backend.nexatech.data.models import Component, Configuration, Inventory, Quotation, QuotationIssuance
from backend.nexatech.data.seed import seed_catalog


PRICE_URL = "/api/configurations/price"
CREATE_URL = "/api/quotations"
JSON_ACCEPT = {"Accept": "application/json"}
ACCESS_COOKIE = "nexatech_quote_access"


@pytest.fixture
def app():
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "ASSEMBLY_CHARGE_MINOR": 250_000,
    })
    with app.app_context():
        assert seed_catalog() == (30, 30)
    return app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def ids(client):
    options = client.get("/api/components").get_json()["components"]
    return {option["sku"]: option["id"] for option in options}


@pytest.fixture
def selections(ids, compatible_skus):
    return {category: ids[sku] for category, sku in compatible_skus.items()}


def assert_no_quotes(app):
    with app.app_context():
        for model in (Configuration, Quotation, QuotationIssuance):
            assert db.session.scalar(select(func.count()).select_from(model)) == 0


def test_price_uses_catalog_prices_and_creates_no_records(app, client, selections):
    response = client.post(PRICE_URL, json={
        "selections": selections, "assembly_charge_minor": 0, "total_minor": 1,
    })

    assert response.status_code == 200
    price = response.get_json()
    assert price["currency"] == "KES"
    assert price["subtotal_minor"] == 11_345_000
    assert price["assembly_charge_minor"] == 250_000
    assert price["total_minor"] == 11_595_000
    assert price["subtotal_minor"] == sum(item["unit_price_minor"] for item in price["items"])
    assert_no_quotes(app)


def test_assembly_charge_is_configurable_from_environment(monkeypatch):
    monkeypatch.setenv("NEXATECH_ASSEMBLY_CHARGE_MINOR", "123456")
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})

    assert app.config["ASSEMBLY_CHARGE_MINOR"] == 123_456


def test_price_endpoint_applies_configured_fee(app, client, selections):
    app.config["ASSEMBLY_CHARGE_MINOR"] = 123_456

    response = client.post(PRICE_URL, json={"selections": selections})

    assert response.status_code == 200
    assert response.get_json()["total_minor"] == 11_468_456


@pytest.mark.parametrize("endpoint", [PRICE_URL, CREATE_URL])
@pytest.mark.parametrize(
    ("category", "sku", "error_code"),
    [
        ("psu", None, "missing_component"),
        ("cpu", "CPU-AMD-7600", "socket_mismatch"),
        ("gpu", "GPU-SAPPHIRE-RX7800XT", "out_of_stock"),
    ],
)
def test_invalid_build_uses_program_a_errors_and_creates_no_records(
    app, client, selections, ids, endpoint, category, sku, error_code,
):
    if sku is None:
        selections.pop(category)
    else:
        selections[category] = ids[sku]

    response = client.post(endpoint, json={"selections": selections})

    assert response.status_code == 422
    result = response.get_json()
    assert not result["valid"]
    assert [issue["code"] for issue in result["errors"]] == [error_code]
    assert response.headers.get("Set-Cookie") is None
    assert_no_quotes(app)


@pytest.mark.parametrize("endpoint", [PRICE_URL, CREATE_URL])
def test_malformed_payload_returns_400(client, endpoint):
    response = client.post(endpoint, json={"selections": []})

    assert response.status_code == 400
    assert response.get_json()["errors"][0]["code"] == "invalid_request"


def test_quotation_persists_configuration_access_and_historical_prices(app, client, selections):
    response = client.post(CREATE_URL, json={"selections": selections})
    assert response.status_code == 201
    body = response.get_json()
    url = body["quotation_url"]
    assert response.headers["Location"] == url == f"/quotations/{body['reference']}"
    assert body["reference"].startswith("NXQ-")
    assert body["pricing"]["total_minor"] == 11_595_000
    assert response.headers["Cache-Control"] == "private, no-store"
    cookie = client.get_cookie(ACCESS_COOKIE, path=url)
    assert cookie is not None and cookie.http_only and cookie.same_site == "Strict"
    assert len(cookie.value) == 43 and cookie.value not in response.get_data(as_text=True)

    with app.app_context():
        issuance = db.session.scalar(select(QuotationIssuance))
        quote = issuance.quotation
        assert issuance.reference == body["reference"]
        assert issuance.owner_digest == sha256(cookie.value.encode("ascii")).hexdigest()
        assert issuance.assembly_charge_minor == 250_000
        assert {item.category: item.component_id for item in quote.configuration.items} == selections
        assert len(quote.items) == 6
        assert {item.component_id: item.unit_price_minor for item in quote.items} == {
            item["component_id"]: item["unit_price_minor"] for item in body["pricing"]["items"]
        }
        assert db.session.get(Inventory, selections["cpu"]).quantity_on_hand == 9

    saved = client.get(url, headers=JSON_ACCEPT)
    assert saved.status_code == 200 and saved.get_json() == body


def test_quotation_is_private_and_access_cookies_are_quote_specific(app, client, selections):
    first = client.post(CREATE_URL, json={"selections": selections}).get_json()
    second = client.post(CREATE_URL, json={"selections": selections}).get_json()
    assert first["reference"] != second["reference"]
    assert client.get(first["quotation_url"]).status_code == 200
    assert client.get(second["quotation_url"]).status_code == 200

    outsider = app.test_client()
    unknown = outsider.get("/quotations/unknown")
    denied = outsider.get(first["quotation_url"])
    assert denied.status_code == unknown.status_code == 404
    assert denied.data == unknown.data
    assert denied.headers["Cache-Control"] == "private, no-store"

    wrong_token = client.get_cookie(ACCESS_COOKIE, path=second["quotation_url"]).value
    outsider.set_cookie(ACCESS_COOKIE, wrong_token, path=first["quotation_url"])
    assert outsider.get(first["quotation_url"]).status_code == 404


def test_quotation_is_rendered_as_html_by_default(client, selections):
    url = client.post(CREATE_URL, json={"selections": selections}).get_json()["quotation_url"]
    response = client.get(url)

    assert response.status_code == 200
    assert response.mimetype == "text/html"
    assert b"Computer build quotation" in response.data
    assert b"KSh 2,500.00" in response.data
    assert b"KSh 115,950.00" in response.data


def test_quotation_cookie_requires_https_when_issued_over_https(client, selections):
    response = client.post(CREATE_URL, json={"selections": selections}, base_url="https://localhost")

    assert response.status_code == 201
    assert "; Secure" in response.headers["Set-Cookie"]


def test_old_quotation_preserves_amounts_after_catalog_and_fee_change(app, client, selections):
    created = client.post(CREATE_URL, json={"selections": selections}).get_json()
    with app.app_context():
        cpu = db.session.get(Component, selections["cpu"])
        cpu.name = "Updated processor name"
        cpu.price_minor += 10_017
        db.session.commit()
    app.config["ASSEMBLY_CHARGE_MINOR"] = 300_000

    now = client.post(PRICE_URL, json={"selections": selections}).get_json()
    historical = client.get(created["quotation_url"], headers=JSON_ACCEPT).get_json()

    assert now["items"][0]["name"] == "Updated processor name"
    assert now["total_minor"] == 11_655_017
    assert historical == created
    assert historical["pricing"]["items"][0]["name"] == "Intel Core i5-12400"


def test_quotation_rechecks_stock_after_a_price_preview(app, client, selections):
    assert client.post(PRICE_URL, json={"selections": selections}).status_code == 200
    with app.app_context():
        db.session.get(Inventory, selections["gpu"]).quantity_on_hand = 0
        db.session.commit()

    response = client.post(CREATE_URL, json={"selections": selections})

    assert response.status_code == 422
    assert response.get_json()["errors"][0]["code"] == "out_of_stock"
    assert_no_quotes(app)


def test_failing_save_rolls_back_build_and_quotation(app, client, selections, monkeypatch):
    store = quotation_queries.store_quotation

    def failing_store(*args, **kwargs):
        store(*args, **kwargs)
        raise RuntimeError("Simulated failure after quotation flush")

    monkeypatch.setattr(quotation_queries, "store_quotation", failing_store)
    with pytest.raises(RuntimeError, match="Simulated failure"):
        client.post(CREATE_URL, json={"selections": selections})

    assert_no_quotes(app)


def test_catalog_seed_upgrades_legacy_schema_without_discarding_rows():
    legacy = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})
    with legacy.app_context():
        previous_tables = [
            table for table in db.metadata.sorted_tables if table.name != "quotation_issuances"
        ]
        db.metadata.create_all(db.engine, tables=previous_tables)
        db.session.add(Quotation(configuration=Configuration(), total_minor=123_456))
        db.session.commit()

        assert seed_catalog() == (30, 30)
        assert "quotation_issuances" in inspect(db.engine).get_table_names()
        assert db.session.scalar(select(Quotation.total_minor)) == 123_456
        assert db.session.scalar(select(QuotationIssuance)) is None
