"""Flask commands for the simulated SQLite catalog."""

import click
from flask.cli import AppGroup
from sqlalchemy import func, inspect, select, text

from .database import db
from .models import Component, Inventory
from .seed import seed_catalog


catalog = AppGroup("catalog", help="Set up and inspect the local hardware catalog.")


@catalog.command("seed")
def seed() -> None:
    """Create the database tables and insert any missing demo catalog records."""
    components_added, stock_added = seed_catalog()
    click.echo(f"SQLite database: {db.engine.url.database}")
    click.echo(f"Components added: {components_added}")
    click.echo(f"Inventory rows added: {stock_added}")


@catalog.command("status")
def status() -> None:
    """Show the catalog table names and stock counts for each category."""
    tables = inspect(db.engine).get_table_names()
    if not {"components", "inventory"}.issubset(tables):
        raise click.ClickException("Catalog tables are missing. Run flask catalog seed first.")

    counts_by_category = (
        select(
            Component.category,
            func.count(Component.id),
            func.count(Inventory.component_id),
            func.count().filter(Inventory.quantity_on_hand == 0),
        )
        .select_from(Component)
        .outerjoin(Component.inventory)
        .group_by(Component.category)
        .order_by(Component.category)
    )
    foreign_keys = db.session.scalar(text("PRAGMA foreign_keys"))
    click.echo(f"SQLite database: {db.engine.url.database}")
    click.echo(f"Tables: {', '.join(tables)}")
    click.echo(f"SQLite foreign keys enabled: {bool(foreign_keys)}")
    click.echo(f"{'Category':<14}{'Components':>12}{'Inventory':>12}{'Out of stock':>15}")
    for category, components, inventory, out_of_stock in db.session.execute(counts_by_category):
        click.echo(f"{category:<14}{components:>12}{inventory:>12}{out_of_stock:>15}")
