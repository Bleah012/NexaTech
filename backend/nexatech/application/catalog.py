"""Expose the hardware catalog as selectable options."""

from ..data import component_queries
from ..data.models import COMPONENT_CATEGORIES, Component


class UnknownCategoryError(ValueError):
    """Raised when the catalog filter names an unsupported hardware category."""


def list_hardware_options(category: str | None = None) -> list[dict[str, object]]:
    """Return catalog options with KES prices, specifications, and stock."""
    if category is not None and category not in COMPONENT_CATEGORIES:
        allowed = ", ".join(COMPONENT_CATEGORIES)
        raise UnknownCategoryError(f"Unknown hardware category '{category}'. Use one of: {allowed}.")

    return [_option(component) for component in component_queries.list_components(category)]


def quantity_on_hand(component: Component) -> int:
    """Treat a missing inventory record as zero stock."""
    return component.inventory.quantity_on_hand if component.inventory is not None else 0


def _option(component: Component) -> dict[str, object]:
    available_units = quantity_on_hand(component)
    specifications = {
        "socket": component.socket,
        "processor_family": component.processor_family,
        "supported_processor_families": component.supported_processor_families,
        "memory_type": component.memory_type,
        "memory_capacity_gb": component.memory_capacity_gb,
        "max_memory_capacity_gb": component.max_memory_capacity_gb,
        "storage_interface": component.storage_interface,
        "supported_storage_interfaces": component.supported_storage_interfaces,
        "storage_capacity_gb": component.storage_capacity_gb,
        "power_draw_w": component.power_draw_w,
        "power_capacity_w": component.power_capacity_w,
    }
    return {
        "id": component.id,
        "sku": component.sku,
        "name": component.name,
        "category": component.category,
        "currency": "KES",
        "price_minor": component.price_minor,
        "quantity_on_hand": available_units,
        "in_stock": available_units > 0,
        "specifications": {key: value for key, value in specifications.items() if value is not None},
    }
