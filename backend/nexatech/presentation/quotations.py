"""Pricing and private quotation routes for Program B."""

from dataclasses import asdict
from re import fullmatch

from flask import Blueprint, Response, current_app, jsonify, make_response, render_template, request, url_for

from ..application.pricing import (
    InvalidBuildError,
    IssuedQuotation,
    PriceBreakdown,
    PriceChangedError,
    PriceLimitError,
    get_account_quotation,
    get_quotation,
    issue_account_quotation,
    issue_quotation,
    price_configuration,
    price_version,
)
from .api import invalid_selections_response, request_selections
from .authentication import current_identity, firebase_mode
from .money import format_kes


quotations = Blueprint("quotations", __name__)
_ACCESS_COOKIE = "nexatech_quote_access"


@quotations.post("/api/configurations/price")
def price() -> Response | tuple[Response, int]:
    """Return an itemized price for a valid build."""
    selections = request_selections()
    if selections is None:
        return invalid_selections_response()

    try:
        result = price_configuration(selections, current_app.config["ASSEMBLY_CHARGE_MINOR"])
    except (InvalidBuildError, PriceLimitError) as error:
        return _pricing_error(error)
    return jsonify(_price_payload(result))


@quotations.post("/api/quotations")
def create_quotation() -> Response | tuple[Response, int]:
    """Save a private quotation and give this client its quote-specific access cookie."""
    selections = request_selections()
    if selections is None:
        return invalid_selections_response()

    payload = request.get_json()
    expected_version = payload.get("price_version")
    if "price_version" in payload and (
        not isinstance(expected_version, str) or not fullmatch(r"[0-9a-f]{64}", expected_version)
    ):
        return jsonify(errors=[{
            "code": "invalid_price_version",
            "message": "Use the price version from the pricing preview.",
        }]), 400

    identity = current_identity() if firebase_mode() else None
    if firebase_mode() and identity is None:
        return jsonify(errors=[{"code": "sign_in_required", "message": "Sign in to save a quotation."}]), 401
    if identity is not None and identity["role"] != "customer":
        return jsonify(errors=[{"code": "quotation_forbidden", "message": "Only customers can save quotations."}]), 403

    charge = current_app.config["ASSEMBLY_CHARGE_MINOR"]
    access_token = None
    try:
        if identity is not None:
            quote = issue_account_quotation(
                selections, charge, owner_uid=identity["uid"], expected_price_version=expected_version,
            )
        else:
            quote, access_token = issue_quotation(selections, charge, expected_price_version=expected_version)
    except PriceChangedError as error:
        return jsonify(
            errors=[{"code": "price_changed", "message": str(error)}],
            pricing=_price_payload(error.pricing),
        ), 409
    except (InvalidBuildError, PriceLimitError) as error:
        return _pricing_error(error)

    payload = _quotation_payload(quote)
    quote_url = payload["quotation_url"]
    response = jsonify(payload)
    response.status_code = 201
    response.headers["Location"] = quote_url
    if access_token is not None:
        response.set_cookie(
            _ACCESS_COOKIE, access_token, path=quote_url, httponly=True,
            secure=request.is_secure, samesite="Strict",
        )
    return _private(response)


@quotations.get("/quotations/<reference>")
def show_quotation(reference: str) -> Response:
    """Serve a saved quote to the client holding its access cookie."""
    if firebase_mode():
        identity = current_identity()
        quote = get_account_quotation(reference, uid=identity["uid"], role=identity["role"]) if identity else None
    else:
        quote = get_quotation(reference, request.cookies.get(_ACCESS_COOKIE))
    if quote is None:
        response = make_response("Quotation not found.", 404)
    elif request.accept_mimetypes.best_match(("text/html", "application/json")) == "application/json":
        response = jsonify(_quotation_payload(quote))
    else:
        response = make_response(render_template("quotation.html", quotation=quote, money=format_kes))
    return _private(response)


def _pricing_payload(pricing: PriceBreakdown) -> dict:
    payload = asdict(pricing)
    for item in payload["items"]:
        item["price_display"] = format_kes(item["unit_price_minor"])
    payload["display"] = {
        "subtotal": format_kes(pricing.subtotal_minor),
        "assembly_charge": format_kes(pricing.assembly_charge_minor),
        "total": format_kes(pricing.total_minor),
    }
    return payload


def _price_payload(pricing: PriceBreakdown) -> dict:
    return _pricing_payload(pricing) | {"price_version": price_version(pricing)}


def _quotation_payload(quote: IssuedQuotation) -> dict:
    return {
        "reference": quote.reference,
        "created_at": quote.created_at,
        "pricing": _pricing_payload(quote.pricing),
        "quotation_url": url_for("quotations.show_quotation", reference=quote.reference),
    }


def _pricing_error(error: InvalidBuildError | PriceLimitError) -> tuple[Response, int]:
    if isinstance(error, InvalidBuildError):
        return jsonify(asdict(error.validation)), 422
    return jsonify(errors=[{"code": "price_out_of_range", "message": str(error)}]), 422


def _private(response: Response) -> Response:
    response.headers["Cache-Control"] = "private, no-store"
    return response
