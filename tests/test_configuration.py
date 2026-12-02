"""Unit tests for Program A against in-memory component objects."""

import pytest

from backend.nexatech.application.configuration import PowerEstimate, validate_configuration
from backend.nexatech.data.catalog import DEMO_CATALOG
from backend.nexatech.data.models import COMPONENT_CATEGORIES, Component, Inventory


@pytest.fixture
def components_by_sku():
    components = {}
    for component_id, entry in enumerate(DEMO_CATALOG, start=1):
        values = entry.copy()
        stock = values.pop("quantity_on_hand")
        component = Component(
            id=component_id, inventory=Inventory(quantity_on_hand=stock), **values
        )
        components[component.sku] = component
    return components


@pytest.fixture
def evaluate(components_by_sku, compatible_skus):
    components_by_id = {part.id: part for part in components_by_sku.values()}

    def run(*, replacements=None, overrides=None):
        chosen_skus = compatible_skus | (replacements or {})
        selections = {category: components_by_sku[sku].id for category, sku in chosen_skus.items()}
        selections.update(overrides or {})

        def lookup(component_ids):
            return {
                component_id: components_by_id[component_id]
                for component_id in component_ids
                if component_id in components_by_id
            }

        return validate_configuration(selections, load_components=lookup)

    return run


def test_compatible_build(evaluate):
    result = evaluate()

    assert result.valid
    assert result.complete and result.selected_count == 6
    assert result.power == PowerEstimate(287, 650)
    assert result.errors == ()


@pytest.mark.parametrize(
    ("replacements", "code", "category", "message_text"),
    [
        ({"cpu": "CPU-AMD-7600"}, "socket_mismatch", "cpu", "LGA1700"),
        ({"cpu": "CPU-INTEL-14600K"}, "unsupported_processor", "cpu", "Core i5-14600K"),
        ({"ram": "RAM-KINGSTON-DDR5-32"}, "ram_type_mismatch", "ram", "DDR4"),
        (
            {
                "cpu": "CPU-AMD-7600",
                "motherboard": "MB-ASROCK-A620M",
                "ram": "RAM-CORSAIR-DDR5-128",
            },
            "ram_capacity_exceeded", "ram", "supports up to 96 GB",
        ),
        (
            {
                "cpu": "CPU-AMD-7600",
                "motherboard": "MB-ASROCK-A620M",
                "ram": "RAM-KINGSTON-DDR5-32",
                "storage": "SSD-TRANSCEND-430S-512GB",
            },
            "storage_interface_mismatch", "storage", "M.2 SATA",
        ),
        (
            {
                "cpu": "CPU-INTEL-14600K",
                "motherboard": "MB-GIGABYTE-B760M",
                "ram": "RAM-KINGSTON-DDR5-32",
                "gpu": "GPU-GIGABYTE-RTX4080S",
                "psu": "PSU-CORSAIR-CV450",
            },
            "insufficient_power", "psu", "559 W",
        ),
    ],
)
def test_complete_incompatible_build(evaluate, replacements, code, category, message_text):
    result = evaluate(replacements=replacements)

    assert not result.valid
    assert result.complete and result.selected_count == 6
    (issue,) = result.errors
    assert (issue.code, issue.category) == (code, category)
    assert message_text in issue.message
    if code == "insufficient_power":
        assert result.power == PowerEstimate(559, 450)


def test_incomplete_build_returns_known_power(evaluate):
    result = evaluate(overrides={"gpu": None, "psu": None})

    assert not result.valid and not result.complete
    assert result.selected_count == 4
    assert result.power == PowerEstimate(172, None)
    assert [(issue.code, issue.category) for issue in result.errors] == [
        ("missing_component", "gpu"), ("missing_component", "psu"),
    ]


def test_empty_build_requires_all_six_categories():
    def unexpected_lookup(_):
        pytest.fail("Empty selections should not query the catalog.")

    result = validate_configuration({}, load_components=unexpected_lookup)

    assert not result.valid and not result.complete
    assert result.selected_count == 0
    assert result.power == PowerEstimate(0, None)
    assert [issue.category for issue in result.errors] == list(COMPONENT_CATEGORIES)
    assert all(issue.code == "missing_component" for issue in result.errors)


def test_zero_stock_component(evaluate):
    result = evaluate(replacements={"gpu": "GPU-SAPPHIRE-RX7800XT"})

    assert not result.valid and result.complete
    (issue,) = result.errors
    assert (issue.code, issue.category) == ("out_of_stock", "gpu")
    assert "Radeon RX 7800 XT" in issue.message


def test_missing_inventory_is_unavailable(evaluate, components_by_sku):
    components_by_sku["GPU-ASUS-RTX4060"].inventory = None

    result = evaluate()

    assert not result.valid and result.complete
    assert [(issue.code, issue.category) for issue in result.errors] == [("out_of_stock", "gpu")]


def test_component_must_match_its_category(evaluate, components_by_sku):
    gpu_id = components_by_sku["GPU-ASUS-RTX4060"].id
    result = evaluate(overrides={"cpu": gpu_id})

    assert not result.valid and not result.complete and result.selected_count == 5
    (issue,) = result.errors
    assert (issue.code, issue.category) == ("wrong_category", "cpu")
    assert "Select a processor" in issue.message


def test_nonexistent_component_id(evaluate):
    result = evaluate(overrides={"cpu": 9999})

    assert not result.valid and not result.complete and result.selected_count == 5
    (issue,) = result.errors
    assert (issue.code, issue.category) == ("component_not_found", "cpu")
    assert "9999" in issue.message


def test_unknown_selection_category(evaluate):
    result = evaluate(overrides={"cooler": 1})

    assert not result.valid and result.complete
    assert [(issue.code, issue.category) for issue in result.errors] == [("unknown_category", "cooler")]


@pytest.mark.parametrize("invalid_id", [0, -1, True, False, "1", 1.0, 2**63, {}])
def test_invalid_component_id_does_not_reach_database(evaluate, invalid_id):
    result = evaluate(overrides={"cpu": invalid_id})

    assert not result.valid and not result.complete
    assert [(issue.code, issue.category) for issue in result.errors] == [
        ("invalid_component_id", "cpu"),
    ]


def test_power_exactly_at_psu_rating(evaluate, components_by_sku):
    components_by_sku["PSU-CORSAIR-CX650"].power_capacity_w = 287

    result = evaluate()

    assert result.valid and result.power == PowerEstimate(287, 287)


def test_reports_multiple_independent_issues(evaluate):
    result = evaluate(replacements={
        "cpu": "CPU-AMD-7600",
        "ram": "RAM-KINGSTON-DDR5-32",
        "gpu": "GPU-SAPPHIRE-RX7800XT",
    })

    assert not result.valid and result.complete
    assert {issue.code for issue in result.errors} == {
        "socket_mismatch", "ram_type_mismatch", "out_of_stock",
    }
