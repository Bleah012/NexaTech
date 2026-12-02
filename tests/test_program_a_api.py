"""Program A HTTP contract checks against an isolated SQLite catalog."""

from collections import Counter

import pytest

from backend.nexatech import create_app
from backend.nexatech.data.database import db
from backend.nexatech.data.models import COMPONENT_CATEGORIES, Configuration, Quotation
from backend.nexatech.data.seed import seed_catalog


@pytest.fixture
def client():
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})
    with app.app_context():
        assert seed_catalog() == (30, 30)
    return app.test_client()


@pytest.fixture
def options_by_sku(client):
    options = client.get("/api/components").json["components"]
    return {option["sku"]: option for option in options}


@pytest.fixture
def compatible_selections(compatible_skus, options_by_sku):
    return {category: options_by_sku[sku]["id"] for category, sku in compatible_skus.items()}


def test_get_components_returns_prices_stock_and_specifications(client):
    response = client.get("/api/components")

    assert response.status_code == 200
    options = response.json["components"]
    assert Counter(option["category"] for option in options) == {
        category: 5 for category in COMPONENT_CATEGORIES
    }
    assert all(option["currency"] == "KES" and type(option["price_minor"]) is int for option in options)
    assert sum(not option["in_stock"] for option in options) == 6
    cpu = next(option for option in options if option["sku"] == "CPU-INTEL-12400")
    assert cpu["specifications"]["socket"] == "LGA1700"
    assert cpu["quantity_on_hand"] == 9 and cpu["in_stock"]


def test_get_components_filters_by_category(client):
    response = client.get("/api/components?category=storage")

    assert response.status_code == 200
    assert [option["category"] for option in response.json["components"]] == ["storage"] * 5


def test_get_components_rejects_unknown_category(client):
    response = client.get("/api/components?category=case")

    assert response.status_code == 400
    (issue,) = response.json["errors"]
    assert (issue["code"], issue["category"]) == ("unknown_category", "case")


def test_validate_complete_build_is_read_only(client, compatible_selections):
    response = client.post("/api/configurations/validate", json={"selections": compatible_selections})

    assert response.status_code == 200
    assert response.json == {
        "valid": True,
        "complete": True,
        "selected_count": 6,
        "power": {"estimated_watts": 287, "psu_capacity_watts": 650},
        "errors": [],
    }
    with client.application.app_context():
        assert db.session.scalar(db.select(Configuration).limit(1)) is None
        assert db.session.scalar(db.select(Quotation).limit(1)) is None
    cpu_id = compatible_selections["cpu"]
    options = client.get("/api/components?category=cpu").json["components"]
    assert next(option for option in options if option["id"] == cpu_id)["quantity_on_hand"] == 9


def test_validate_incomplete_build_returns_structured_issues(client, compatible_selections):
    compatible_selections.pop("psu")
    response = client.post("/api/configurations/validate", json={"selections": compatible_selections})

    assert response.status_code == 200
    result = response.json
    assert not result["valid"] and not result["complete"]
    assert result["selected_count"] == 5
    assert result["errors"] == [
        {"code": "missing_component", "category": "psu", "message": "Select a power supply."}
    ]


def test_validate_unavailable_component(client, compatible_selections, options_by_sku):
    compatible_selections["gpu"] = options_by_sku["GPU-SAPPHIRE-RX7800XT"]["id"]
    response = client.post("/api/configurations/validate", json={"selections": compatible_selections})

    assert response.status_code == 200
    result = response.json
    assert not result["valid"] and result["complete"]
    assert result["errors"][0]["code"] == "out_of_stock"


@pytest.mark.parametrize("payload", [[], {}, {"selections": []}, {"selections": None}])
def test_validate_rejects_invalid_request_shape(client, payload):
    response = client.post("/api/configurations/validate", json=payload)

    assert response.status_code == 400
    assert response.json["errors"][0]["code"] == "invalid_request"


def test_validate_rejects_malformed_json(client):
    response = client.post("/api/configurations/validate", data="{", content_type="application/json")

    assert response.status_code == 400
    assert response.json["errors"][0]["code"] == "invalid_request"
