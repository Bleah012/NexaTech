"""Firestore implementation for NexaTech's catalog and quotation storage."""

from os import environ
from re import fullmatch
from uuid import uuid4

import firebase_admin
from firebase_admin import credentials
from flask import current_app
from google.auth.credentials import AnonymousCredentials
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter

from .models import Component, Inventory


class EmulatorCredential(credentials.Base):
    """Connect SDK clients to the local Firebase emulators without cloud credentials."""

    def get_credential(self):
        return AnonymousCredentials()


def enabled() -> bool:
    return bool(current_app.config.get("FIREBASE_PROJECT_ID"))


def configure_firebase(app) -> None:
    project = app.config["FIREBASE_PROJECT_ID"]
    firestore_host = environ.get("FIRESTORE_EMULATOR_HOST")
    auth_host = environ.get("FIREBASE_AUTH_EMULATOR_HOST")
    if bool(firestore_host) != bool(auth_host):
        raise ValueError("Set both Firebase emulator hosts, or unset both for a cloud project.")
    if project.startswith("demo-") and not firestore_host:
        raise ValueError("A demo Firebase project requires the local emulator hosts.")
    credential = EmulatorCredential() if firestore_host else None
    firebase = firebase_admin.initialize_app(
        credential, {"projectId": project}, name=f"nexatech-{uuid4().hex}"
    )
    client = firestore.Client(
        project=project,
        credentials=firebase.credential.get_credential(),
    )
    app.extensions["nexatech_firebase"] = firebase
    app.extensions["nexatech_firestore"] = client


def firebase_app():
    return current_app.extensions["nexatech_firebase"]


def client():
    return current_app.extensions["nexatech_firestore"]


def _component(snapshot):
    fields = snapshot.to_dict()
    quantity = fields.pop("quantity_on_hand")
    return Component(**fields, inventory=Inventory(quantity_on_hand=quantity))


def list_components(category=None):
    query = client().collection("components")
    if category is not None:
        query = query.where(filter=FieldFilter("category", "==", category))
    return sorted(
        (_component(snapshot) for snapshot in query.stream()),
        key=lambda part: (part.category, part.name, part.id),
    )


def load_components(ids, transaction=None):
    references = [client().collection("components").document(str(value)) for value in dict.fromkeys(ids)]
    if not references:
        return {}
    return {
        int(snapshot.id): _component(snapshot)
        for snapshot in client().get_all(references, transaction=transaction)
        if snapshot.exists
    }


def write_missing_components(entries):
    """Keep the imported SQLite IDs stable and preserve existing Firestore records."""
    db = client()
    entries = list(entries)
    references = [db.collection("components").document(str(entry["id"])) for entry in entries]

    @firestore.transactional
    def insert_missing(transaction):
        existing = {
            snapshot.id: snapshot.to_dict()["sku"]
            for snapshot in db.get_all(references, transaction=transaction)
            if snapshot.exists
        }
        count = 0
        for reference, entry in zip(references, entries):
            if reference.id in existing:
                if existing[reference.id] != entry["sku"]:
                    raise ValueError(f"Firestore component ID {reference.id} belongs to a different SKU.")
            else:
                transaction.create(reference, entry)
                count += 1
        return count

    return insert_missing(db.transaction())


def issue_transaction(operation):
    """Run the stock/price read and both quotation writes atomically."""
    db = client()

    @firestore.transactional
    def run(transaction):
        return operation(transaction)

    return run(db.transaction())


def save_quotation(transaction, reference, owner_uid, selections, quotation):
    db = client()
    transaction.create(db.collection("configurations").document(reference), {
        "owner_uid": owner_uid, "selections": selections, "created_at": quotation["created_at"],
    })
    transaction.create(db.collection("quotations").document(reference), quotation | {"owner_uid": owner_uid})


def find_quotation(reference):
    if not fullmatch(r"NXQ-[0-9A-F]{32}", reference):
        return None
    snapshot = client().collection("quotations").document(reference).get()
    return snapshot.to_dict() if snapshot.exists else None
