"""Validate hardware selections and estimate the power draw of a build."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from ..data.component_queries import find_components_by_ids
from ..data.models import COMPONENT_CATEGORIES, Component
from .catalog import quantity_on_hand


_CATEGORY_NAMES = {
    "cpu": "processor",
    "motherboard": "motherboard",
    "ram": "memory kit",
    "storage": "storage drive",
    "gpu": "graphics card",
    "psu": "power supply",
}
_STORAGE_NAMES = {"m2_nvme": "M.2 NVMe", "m2_sata": "M.2 SATA", "sata": "SATA"}
_MAX_COMPONENT_ID = 2**63 - 1


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    category: str
    message: str


@dataclass(frozen=True)
class PowerEstimate:
    estimated_watts: int
    psu_capacity_watts: int | None


@dataclass(frozen=True)
class ValidationResult:
    valid: bool
    complete: bool
    selected_count: int
    power: PowerEstimate
    errors: tuple[ValidationIssue, ...]


def validate_configuration(
    selections: Mapping[str, object],
    *,
    load_components: Callable[[Iterable[int]], Mapping[int, Component]] = find_components_by_ids,
) -> ValidationResult:
    """Check required selections, availability, and compatibility without writing to the database."""
    _, validation = resolve_configuration(selections, load_components=load_components)
    return validation


def validate_configuration_with_stock(
    selections: Mapping[str, object],
) -> tuple[ValidationResult, dict[str, int]]:
    """Report current stock for each resolved selection alongside its validation."""
    selected, validation = resolve_configuration(selections)
    return validation, {category: quantity_on_hand(part) for category, part in selected.items()}


def resolve_configuration(
    selections: Mapping[str, object],
    *,
    load_components: Callable[[Iterable[int]], Mapping[int, Component]] = find_components_by_ids,
) -> tuple[dict[str, Component], ValidationResult]:
    """Return the resolved components and their Program A validation result."""
    errors = [
        ValidationIssue("unknown_category", key, f"Unknown hardware category '{key}'.")
        for key in selections
        if key not in COMPONENT_CATEGORIES
    ]
    requested_ids = _component_ids(selections, errors)
    catalog = load_components(requested_ids.values()) if requested_ids else {}
    selected: dict[str, Component] = {}

    for category, component_id in requested_ids.items():
        component = catalog.get(component_id)
        if component is None:
            errors.append(ValidationIssue(
                "component_not_found", category, f"No catalog component has ID {component_id}."
            ))
            continue

        if component.category != category:
            errors.append(ValidationIssue(
                "wrong_category", category,
                f"{component.name} is in the {component.category} category. "
                f"Select a {_CATEGORY_NAMES[category]} for this slot.",
            ))
            continue

        selected[category] = component
        if quantity_on_hand(component) == 0:
            errors.append(ValidationIssue("out_of_stock", category, f"{component.name} is out of stock."))

    errors.extend(_motherboard_issues(selected))
    estimated_watts = sum(component.power_draw_w or 0 for component in selected.values())
    psu = selected.get("psu")
    psu_capacity = psu.power_capacity_w if psu is not None else None
    if psu_capacity is not None and estimated_watts > psu_capacity:
        errors.append(ValidationIssue(
            "insufficient_power", "psu",
            f"Estimated draw is {estimated_watts} W. The selected PSU is rated for {psu_capacity} W.",
        ))

    return selected, ValidationResult(
        valid=not errors,
        complete=len(selected) == len(COMPONENT_CATEGORIES),
        selected_count=len(selected),
        power=PowerEstimate(estimated_watts, psu_capacity),
        errors=tuple(errors),
    )


def _component_ids(
    selections: Mapping[str, object], errors: list[ValidationIssue]
) -> dict[str, int]:
    requested_ids: dict[str, int] = {}
    for category in COMPONENT_CATEGORIES:
        component_id = selections.get(category)
        if component_id is None:
            errors.append(ValidationIssue(
                "missing_component", category, f"Select a {_CATEGORY_NAMES[category]}."
            ))
        elif type(component_id) is not int or not 1 <= component_id <= _MAX_COMPONENT_ID:
            errors.append(ValidationIssue(
                "invalid_component_id", category, "Select a component using a positive integer ID."
            ))
        else:
            requested_ids[category] = component_id
    return requested_ids


def _motherboard_issues(selected: Mapping[str, Component]) -> list[ValidationIssue]:
    motherboard = selected.get("motherboard")
    if motherboard is None:
        return []

    errors: list[ValidationIssue] = []
    cpu = selected.get("cpu")
    if cpu is not None:
        if cpu.socket != motherboard.socket:
            errors.append(ValidationIssue(
                "socket_mismatch", "cpu",
                f"{cpu.name} uses {cpu.socket}. {motherboard.name} requires {motherboard.socket}.",
            ))
        elif cpu.processor_family not in (motherboard.supported_processor_families or []):
            errors.append(ValidationIssue(
                "unsupported_processor", "cpu",
                f"{motherboard.name} does not list {cpu.name} in its supported processor families.",
            ))

    ram = selected.get("ram")
    if ram is not None:
        if ram.memory_type != motherboard.memory_type:
            errors.append(ValidationIssue(
                "ram_type_mismatch", "ram",
                f"{ram.name} uses {ram.memory_type}. {motherboard.name} requires {motherboard.memory_type}.",
            ))
        capacity = ram.memory_capacity_gb
        maximum = motherboard.max_memory_capacity_gb
        if capacity is not None and maximum is not None and capacity > maximum:
            errors.append(ValidationIssue(
                "ram_capacity_exceeded", "ram",
                f"The selected memory kit has {capacity} GB. {motherboard.name} supports up to {maximum} GB.",
            ))

    drive = selected.get("storage")
    interfaces = motherboard.supported_storage_interfaces or []
    if drive is not None and drive.storage_interface not in interfaces:
        drive_interface = _STORAGE_NAMES.get(drive.storage_interface or "", drive.storage_interface)
        supported = ", ".join(_STORAGE_NAMES.get(interface, interface) for interface in interfaces)
        errors.append(ValidationIssue(
            "storage_interface_mismatch", "storage",
            f"{drive.name} uses {drive_interface}. {motherboard.name} supports {supported}.",
        ))

    return errors
