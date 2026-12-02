"""Read the hardware catalog and its stock in single database queries."""

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from . import firebase_store
from .database import db
from .models import Component


_components_with_inventory = select(Component).options(joinedload(Component.inventory))


def list_components(category: str | None = None) -> list[Component]:
    """Return all catalog options, including unavailable components."""
    if firebase_store.enabled():
        return firebase_store.list_components(category)
    statement = _components_with_inventory.order_by(
        Component.category, Component.name, Component.id
    )
    if category is not None:
        statement = statement.where(Component.category == category)
    return list(db.session.scalars(statement))


def find_components_by_ids(component_ids: Iterable[int]) -> dict[int, Component]:
    """Load all requested components and their inventory in one query."""
    if firebase_store.enabled():
        return firebase_store.load_components(component_ids)
    unique_ids = tuple(dict.fromkeys(component_ids))
    if not unique_ids:
        return {}

    statement = _components_with_inventory.where(Component.id.in_(unique_ids))
    return {component.id: component for component in db.session.scalars(statement)}
