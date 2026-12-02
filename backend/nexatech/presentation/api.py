"""HTTP endpoints for the hardware catalog and build validation."""

from dataclasses import asdict

from flask import Blueprint, Response, jsonify, request

from ..application.catalog import UnknownCategoryError, list_hardware_options
from ..application.configuration import validate_configuration, validate_configuration_with_stock
from .money import format_kes


hardware_api = Blueprint("hardware_api", __name__, url_prefix="/api")


@hardware_api.get("/components")
def components() -> Response | tuple[Response, int]:
    """Return hardware options, optionally filtered by category."""
    category = request.args.get("category")
    try:
        options = list_hardware_options(category)
    except UnknownCategoryError as error:
        return jsonify(errors=[{
            "code": "unknown_category", "category": category, "message": str(error),
        }]), 400
    return jsonify(components=[
        option | {"price_display": format_kes(int(option["price_minor"]))}
        for option in options
    ])


@hardware_api.post("/configurations/validate")
def validate() -> Response | tuple[Response, int]:
    """Evaluate submitted selections and return a structured validation result."""
    selections = request_selections()
    if selections is None:
        return invalid_selections_response()
    if request.args.get("include_stock") == "1":
        validation, stock = validate_configuration_with_stock(selections)
        return jsonify(asdict(validation) | {"stock": stock})
    return jsonify(asdict(validate_configuration(selections)))


def request_selections() -> dict[str, object] | None:
    """Return a valid JSON selections envelope, including an empty mapping."""
    payload = request.get_json(silent=True)
    if isinstance(payload, dict) and isinstance(payload.get("selections"), dict):
        return payload["selections"]
    return None


def invalid_selections_response() -> tuple[Response, int]:
    return jsonify(errors=[{
        "code": "invalid_request",
        "message": "Send a JSON object with a selections object keyed by hardware category.",
    }]), 400
