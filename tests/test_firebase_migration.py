"""Verify NexaTech against real local Firebase emulators when they are available."""

from os import environ
from uuid import uuid4

import pytest
from sqlalchemy.engine import URL

from backend.nexatech import create_app
from backend.nexatech.data import firebase_identity, firebase_store
from backend.nexatech.data.catalog import DEMO_CATALOG
from backend.nexatech.data.database import db
from backend.nexatech.data.seed import seed_catalog


pytestmark = pytest.mark.skipif(
    not all(environ.get(key) for key in ("FIRESTORE_EMULATOR_HOST", "FIREBASE_AUTH_EMULATOR_HOST")),
    reason="Start the two Firebase emulators to exercise the Firebase provider.",
)


def test_firestore_catalog_role_checks_and_account_quote(compatible_skus):
    suffix = uuid4().hex[:8]
    app = create_app({"TESTING": True, "FIREBASE_PROJECT_ID": environ.get("GCLOUD_PROJECT", "demo-nexatech")})
    password = "Local-qa-" + suffix
    accounts = {}
    with app.app_context():
        records = [dict(entry, id=i) for i, entry in enumerate(DEMO_CATALOG, start=1)]
        assert firebase_store.write_missing_components(records) == 30
        assert firebase_store.write_missing_components(records) == 0
        for label, role in (("buyer", "customer"), ("other", "customer"), ("staff", "sales"), ("ops", "administrator")):
            email = label + "-" + suffix + "@example.test"
            firebase_identity.create_user(email, password)
            firebase_identity.set_role(email, role)
            client = app.test_client()
            sign_in = client.post("/api/session", json={"email": email, "password": password})
            assert sign_in.status_code == 200 and "HttpOnly" in sign_in.headers["Set-Cookie"]
            accounts[label] = client

    visitor = app.test_client()
    catalog = visitor.get("/api/components").get_json()["components"]
    ids = {part["sku"]: part["id"] for part in catalog}
    selections = {category: ids[sku] for category, sku in compatible_skus.items()}
    payload = {"selections": selections}
    assert len(ids) == 30
    assert visitor.post("/api/configurations/validate", json=payload).get_json()["valid"]
    price = visitor.post("/api/configurations/price", json=payload).get_json()
    assert price["total_minor"] == 11_595_000
    payload["price_version"] = price["price_version"]

    assert visitor.post("/api/quotations", json=payload).status_code == 401
    assert accounts["staff"].post("/api/quotations", json=payload).status_code == 403
    assert accounts["ops"].post("/api/quotations", json=payload).status_code == 403
    bad = selections | {"gpu": ids["GPU-SAPPHIRE-RX7800XT"]}
    assert accounts["buyer"].post("/api/quotations", json={"selections": bad}).status_code == 422

    saved = accounts["buyer"].post("/api/quotations", json=payload)
    assert saved.status_code == 201
    quote = saved.get_json()
    assert quote["pricing"]["display"]["total"] == "KSh 115,950.00"
    route = quote["quotation_url"]
    assert accounts["buyer"].get(route).status_code == 200
    assert accounts["staff"].get(route).status_code == 200
    assert accounts["other"].get(route).status_code == 404
    assert accounts["ops"].get(route).status_code == 404
    assert visitor.get(route).status_code == 404
    with app.app_context():
        persisted = firebase_store.client().collection("quotations").document(quote["reference"]).get().to_dict()
        saved_build = firebase_store.client().collection("configurations").document(quote["reference"]).get().to_dict()
        assert len(persisted["pricing"]["items"]) == 6
        assert sum(part["unit_price_minor"] for part in persisted["pricing"]["items"]) == 11_345_000
        assert saved_build["selections"] == selections
        assert persisted["owner_uid"] == saved_build["owner_uid"]

    assert accounts["buyer"].post("/api/session/end", json={}).status_code == 200
    assert accounts["buyer"].get(route).status_code == 404


def test_backup_import_excludes_legacy_configs_and_quotes(tmp_path, compatible_skus):
    backup = tmp_path / "legacy.sqlite3"
    legacy = create_app({
        "TESTING": True,
        "FIREBASE_PROJECT_ID": None,
        "SQLALCHEMY_DATABASE_URI": URL.create("sqlite", database=str(backup)),
    })
    with legacy.app_context():
        assert seed_catalog() == (30, 30)
    with legacy.test_client() as client:
        parts = client.get("/api/components").get_json()["components"]
        ids = {part["sku"]: part["id"] for part in parts}
        selections = {category: ids[sku] for category, sku in compatible_skus.items()}
        assert client.post("/api/quotations", json={"selections": selections}).status_code == 201
    with legacy.app_context():
        db.engine.dispose()

    app = create_app({"TESTING": True, "FIREBASE_PROJECT_ID": "demo-nexa-import-" + uuid4().hex[:8]})
    runner = app.test_cli_runner()
    arguments = ["firebase", "catalog-import", str(backup)]
    first = runner.invoke(args=arguments)
    assert first.exit_code == 0 and "Firestore components added: 30." in first.output, first.exception
    again = runner.invoke(args=arguments)
    assert again.exit_code == 0 and "Firestore components added: 0." in again.output, again.exception
    with app.app_context():
        cloud = firebase_store.client()
        assert not list(cloud.collection("quotations").stream())
        assert not list(cloud.collection("configurations").stream())
