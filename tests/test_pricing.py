"""Unit tests for Program B pricing and reuse of Program A rules."""

import pytest

from backend.nexatech.application.pricing import (
    DEFAULT_ASSEMBLY_CHARGE_MINOR,
    MAX_PRICE_MINOR,
    InvalidBuildError,
    PriceLimitError,
    price_configuration,
)
from backend.nexatech.data.catalog import DEMO_CATALOG
from backend.nexatech.data.models import Component, Inventory


@pytest.fixture
def demo_components():
    components = {}
    for component_id, entry in enumerate(DEMO_CATALOG, start=1):
        values = entry.copy()
        stock = values.pop("quantity_on_hand")
        part = Component(id=component_id, inventory=Inventory(quantity_on_hand=stock), **values)
        components[part.sku] = part
    return components


@pytest.fixture
def price_build(demo_components, compatible_skus):
    by_id = {part.id: part for part in demo_components.values()}

    def run(*, assembly_charge=DEFAULT_ASSEMBLY_CHARGE_MINOR, changes=None, omit=None):
        choices = compatible_skus | (changes or {})
        selections = {category: demo_components[sku].id for category, sku in choices.items()}
        if omit is not None:
            selections.pop(omit)
        return price_configuration(
            selections, assembly_charge,
            load_components=lambda ids: {component_id: by_id[component_id] for component_id in ids},
        )

    return run


def test_price_breakdown_in_integer_minor_units(price_build):
    price = price_build()

    assert price.currency == "KES"
    assert [part.category for part in price.items] == ["cpu", "motherboard", "ram", "storage", "gpu", "psu"]
    assert [part.unit_price_minor for part in price.items] == [
        2_050_000, 1_950_000, 630_000, 985_000, 4_650_000, 1_080_000,
    ]
    assert (price.subtotal_minor, price.assembly_charge_minor, price.total_minor) == (
        11_345_000, 250_000, 11_595_000,
    )
    assert type(price.total_minor) is int


def test_configured_fee_and_fractional_shillings_stay_exact(price_build, demo_components):
    demo_components["CPU-INTEL-12400"].price_minor += 17
    price = price_build(assembly_charge=123_456)

    assert price.subtotal_minor == 11_345_017
    assert price.assembly_charge_minor == 123_456
    assert price.total_minor == 11_468_473


@pytest.mark.parametrize(
    ("options", "expected_code"),
    [
        ({"omit": "psu"}, "missing_component"),
        ({"changes": {"cpu": "CPU-AMD-7600"}}, "socket_mismatch"),
        ({"changes": {"gpu": "GPU-SAPPHIRE-RX7800XT"}}, "out_of_stock"),
    ],
)
def test_price_requires_a_valid_complete_available_build(price_build, options, expected_code):
    with pytest.raises(InvalidBuildError) as error:
        price_build(**options)

    assert [issue.code for issue in error.value.validation.errors] == [expected_code]


def test_price_above_sqlite_integer_limit_is_rejected(price_build, demo_components):
    demo_components["CPU-INTEL-12400"].price_minor = MAX_PRICE_MINOR

    with pytest.raises(PriceLimitError):
        price_build()
