"""Operator commands to seed Firestore and manage Firebase claims."""

from contextlib import closing
from json import loads
from pathlib import Path
import sqlite3

import click
from flask.cli import AppGroup

from . import firebase_identity, firebase_store
from .catalog import DEMO_CATALOG


firebase_commands = AppGroup("firebase")
_ROLES = ("customer", "sales", "administrator")


@firebase_commands.command("catalog-seed")
def seed() -> None:
    count = firebase_store.write_missing_components(
        dict(entry, id=index) for index, entry in enumerate(DEMO_CATALOG, start=1)
    )
    click.echo(f"Firestore components added: {count}")


@firebase_commands.command("catalog-import")
@click.argument("source", type=click.Path(path_type=Path, exists=True, dir_okay=False))
def import_catalog(source: Path) -> None:
    """Copy only the catalog and stock from a read-only SQLite backup."""
    with closing(sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            "SELECT c.*, COALESCE(i.quantity_on_hand, 0) AS quantity_on_hand "
            "FROM components c LEFT JOIN inventory i ON i.component_id = c.id ORDER BY c.id"
        )
        entries = [dict(row) for row in rows]
    for entry in entries:
        for field in ("supported_processor_families", "supported_storage_interfaces"):
            if isinstance(entry[field], str):
                entry[field] = loads(entry[field])
    count = firebase_store.write_missing_components(entries)
    click.echo(f"Firestore components added: {count}. The catalog import reads component and inventory tables only.")


@firebase_commands.command("create-user")
@click.argument("email")
@click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
@click.option("--role", type=click.Choice(_ROLES), default="customer", show_default=True)
def create_user(email: str, password: str, role: str) -> None:
    firebase_identity.create_user(email, password)
    uid = firebase_identity.set_role(email, role)
    click.echo(f"Firebase account created with role {role} and UID {uid}.")


@firebase_commands.command("set-role")
@click.argument("email")
@click.argument("role", type=click.Choice(_ROLES))
def set_role(email: str, role: str) -> None:
    uid = firebase_identity.set_role(email, role)
    click.echo(f"Role {role} set for UID {uid}. Sign in again to load the updated claim.")
