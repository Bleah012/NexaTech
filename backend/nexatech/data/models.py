"""SQLite-backed catalog, configurations, and quotation records.

All monetary fields ending in _minor store integer KES minor units.
"""

from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import db


COMPONENT_CATEGORIES = ("cpu", "motherboard", "ram", "storage", "gpu", "psu")

component_category = Enum(
    *COMPONENT_CATEGORIES,
    name="component_category",
    native_enum=False,
    create_constraint=True,
    validate_strings=True,
)


class Component(db.Model):
    """A selectable hardware model and its category-specific specifications."""

    __tablename__ = "components"
    __table_args__ = (
        UniqueConstraint("id", "category", name="uq_components_id_category"),
        CheckConstraint(
            "typeof(price_minor) = 'integer' AND price_minor >= 0",
            name="ck_components_price_minor",
        ),
        CheckConstraint(
            "category NOT IN ('cpu', 'motherboard') OR nullif(trim(socket), '') IS NOT NULL",
            name="ck_components_required_socket",
        ),
        CheckConstraint(
            "category != 'cpu' OR nullif(trim(processor_family), '') IS NOT NULL",
            name="ck_components_required_processor_family",
        ),
        CheckConstraint(
            "category NOT IN ('ram', 'motherboard') OR "
            "(memory_type IS NOT NULL AND memory_type IN ('DDR4', 'DDR5'))",
            name="ck_components_required_memory_type",
        ),
        CheckConstraint(
            "category != 'ram' OR "
            "(typeof(memory_capacity_gb) = 'integer' AND memory_capacity_gb > 0)",
            name="ck_components_ram_capacity",
        ),
        CheckConstraint(
            "category != 'motherboard' OR ("
            "typeof(max_memory_capacity_gb) = 'integer' AND max_memory_capacity_gb > 0 AND "
            "json_type(supported_processor_families) IS 'array' AND "
            "json_array_length(supported_processor_families) > 0 AND "
            "json_type(supported_storage_interfaces) IS 'array' AND "
            "json_array_length(supported_storage_interfaces) > 0)",
            name="ck_components_motherboard_specs",
        ),
        CheckConstraint(
            "category != 'storage' OR ("
            "storage_interface IS NOT NULL AND storage_interface IN ('m2_nvme', 'm2_sata', 'sata') AND "
            "typeof(storage_capacity_gb) = 'integer' AND storage_capacity_gb > 0)",
            name="ck_components_storage_specs",
        ),
        CheckConstraint(
            "(category = 'psu' AND power_draw_w IS NULL AND "
            "typeof(power_capacity_w) = 'integer' AND power_capacity_w > 0) OR "
            "(category != 'psu' AND power_capacity_w IS NULL AND "
            "typeof(power_draw_w) = 'integer' AND power_draw_w > 0)",
            name="ck_components_power_specs",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(48), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(component_category, index=True)
    price_minor: Mapped[int]
    socket: Mapped[str | None] = mapped_column(String(16))
    processor_family: Mapped[str | None] = mapped_column(String(32))
    supported_processor_families: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True))
    memory_type: Mapped[str | None] = mapped_column(String(8))
    memory_capacity_gb: Mapped[int | None]
    max_memory_capacity_gb: Mapped[int | None]
    storage_interface: Mapped[str | None] = mapped_column(String(16))
    supported_storage_interfaces: Mapped[list[str] | None] = mapped_column(JSON(none_as_null=True))
    storage_capacity_gb: Mapped[int | None]
    power_draw_w: Mapped[int | None]
    power_capacity_w: Mapped[int | None]

    inventory: Mapped["Inventory | None"] = relationship(
        back_populates="component", cascade="all, delete-orphan", passive_deletes=True
    )


class Inventory(db.Model):
    """Stock on hand for one catalog component."""

    __tablename__ = "inventory"
    __table_args__ = (
        CheckConstraint(
            "typeof(quantity_on_hand) = 'integer' AND quantity_on_hand >= 0",
            name="ck_inventory_quantity",
        ),
    )

    component_id: Mapped[int] = mapped_column(
        ForeignKey("components.id", ondelete="CASCADE"), primary_key=True
    )
    quantity_on_hand: Mapped[int] = mapped_column(server_default="0")

    component: Mapped[Component] = relationship(back_populates="inventory")


class Configuration(db.Model):
    """A saved build with one selection per hardware category."""

    __tablename__ = "configurations"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.current_timestamp())

    items: Mapped[list["ConfigurationItem"]] = relationship(
        back_populates="configuration", cascade="all, delete-orphan", passive_deletes=True
    )
    quotations: Mapped[list["Quotation"]] = relationship(
        back_populates="configuration", passive_deletes="all"
    )


class ConfigurationItem(db.Model):
    """A component selection within a saved build."""

    __tablename__ = "configuration_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["component_id", "category"],
            ["components.id", "components.category"],
            ondelete="RESTRICT",
            name="fk_configuration_items_component_category",
        ),
        UniqueConstraint("configuration_id", "category", name="uq_configuration_items_category"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    configuration_id: Mapped[int] = mapped_column(
        ForeignKey("configurations.id", ondelete="CASCADE")
    )
    component_id: Mapped[int] = mapped_column(index=True)
    category: Mapped[str] = mapped_column(component_category)

    configuration: Mapped[Configuration] = relationship(back_populates="items")
    component: Mapped[Component] = relationship()


class Quotation(db.Model):
    """A saved KES quotation for a configuration."""

    __tablename__ = "quotations"
    __table_args__ = (
        CheckConstraint("currency = 'KES'", name="ck_quotations_currency"),
        CheckConstraint(
            "typeof(total_minor) = 'integer' AND total_minor >= 0",
            name="ck_quotations_total_minor",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    configuration_id: Mapped[int] = mapped_column(
        ForeignKey("configurations.id", ondelete="RESTRICT"), index=True
    )
    currency: Mapped[str] = mapped_column(String(3), server_default="KES")
    total_minor: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.current_timestamp())

    configuration: Mapped[Configuration] = relationship(back_populates="quotations")
    items: Mapped[list["QuotationItem"]] = relationship(
        back_populates="quotation", cascade="all, delete-orphan", passive_deletes=True
    )


class QuotationItem(db.Model):
    """A priced component line with its quoted name and price at issue."""

    __tablename__ = "quotation_items"
    __table_args__ = (
        UniqueConstraint("quotation_id", "component_id", name="uq_quotation_items_component"),
        CheckConstraint(
            "typeof(unit_price_minor) = 'integer' AND unit_price_minor >= 0",
            name="ck_quotation_items_unit_price_minor",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    quotation_id: Mapped[int] = mapped_column(ForeignKey("quotations.id", ondelete="CASCADE"))
    component_id: Mapped[int] = mapped_column(
        ForeignKey("components.id", ondelete="RESTRICT"), index=True
    )
    component_name: Mapped[str] = mapped_column(String(120))
    unit_price_minor: Mapped[int]

    quotation: Mapped[Quotation] = relationship(back_populates="items")
    component: Mapped[Component] = relationship()


class QuotationIssuance(db.Model):
    """Private reference and assembly charge recorded when a quotation is issued."""

    __tablename__ = "quotation_issuances"
    __table_args__ = (
        CheckConstraint(
            "typeof(assembly_charge_minor) = 'integer' AND assembly_charge_minor >= 0",
            name="ck_quotation_issuances_assembly_charge",
        ),
        CheckConstraint("length(owner_digest) = 64", name="ck_quotation_issuances_owner_digest"),
    )

    quotation_id: Mapped[int] = mapped_column(
        ForeignKey("quotations.id", ondelete="CASCADE"), primary_key=True
    )
    reference: Mapped[str] = mapped_column(String(48), unique=True)
    owner_digest: Mapped[str] = mapped_column(String(64))
    assembly_charge_minor: Mapped[int]

    quotation: Mapped[Quotation] = relationship()
