"""Store and retrieve immutable quotation amounts using the data layer."""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from secrets import token_hex

from sqlalchemy import select
from sqlalchemy.orm import joinedload, selectinload

from .database import db
from .models import Component, Configuration, ConfigurationItem, Quotation, QuotationIssuance, QuotationItem


@contextmanager
def quotation_transaction() -> Iterator[None]:
    """Keep catalog validation, the price snapshot, and saved rows in one SQLite transaction."""
    with db.session.begin():
        db.session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        yield


def store_quotation(
    components: Iterable[Component],
    *,
    owner_digest: str,
    assembly_charge_minor: int,
    total_minor: int,
) -> QuotationIssuance:
    """Record the selected configuration and copy the component names and prices."""
    selected = tuple(components)
    build = Configuration(items=[ConfigurationItem(component=part) for part in selected])
    quotation = Quotation(
        configuration=build,
        total_minor=total_minor,
        items=[
            QuotationItem(
                component=part, component_name=part.name, unit_price_minor=part.price_minor
            )
            for part in selected
        ],
    )
    db.session.add(quotation)
    db.session.flush()

    issuance = QuotationIssuance(
        quotation=quotation,
        reference=f"NXQ-{quotation.id:06d}-{token_hex(8).upper()}",
        owner_digest=owner_digest,
        assembly_charge_minor=assembly_charge_minor,
    )
    db.session.add(issuance)
    return issuance


def find_quotation(reference: str, owner_digest: str) -> QuotationIssuance | None:
    """Look up a saved quotation using both its public reference and private owner digest."""
    statement = (
        select(QuotationIssuance)
        .where(
            QuotationIssuance.reference == reference,
            QuotationIssuance.owner_digest == owner_digest,
        )
        .options(
            joinedload(QuotationIssuance.quotation)
            .selectinload(Quotation.items)
            .joinedload(QuotationItem.component)
        )
    )
    return db.session.scalar(statement)
