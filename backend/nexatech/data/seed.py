"""Insert the simulated catalog and initial stock without overwriting existing rows."""

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from .catalog import DEMO_CATALOG
from .database import db
from .models import Component, Inventory


def seed_catalog() -> tuple[int, int]:
    """Create the schema and return counts of newly inserted components and stock rows."""
    components_added = 0
    stock_added = 0

    with db.session.begin():
        connection = db.session.connection()
        # Serialize first-time schema creation and seeding with other SQLite writers.
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        db.metadata.create_all(connection)

        for entry in DEMO_CATALOG:
            values = entry.copy()
            stock = values.pop("quantity_on_hand")
            insert_component = (
                insert(Component.__table__)
                .values(values)
                .on_conflict_do_nothing(index_elements=[Component.sku])
            )
            components_added += connection.execute(insert_component).rowcount
            component_id = connection.scalar(
                select(Component.id).where(Component.sku == entry["sku"])
            )
            insert_stock = (
                insert(Inventory.__table__)
                .values(component_id=component_id, quantity_on_hand=stock)
                .on_conflict_do_nothing(index_elements=[Inventory.component_id])
            )
            stock_added += connection.execute(insert_stock).rowcount

    return components_added, stock_added
