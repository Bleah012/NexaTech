"""Calculate KES prices and issue private quotations for validated builds."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from uuid import uuid4
from hashlib import sha256
from json import dumps
from re import fullmatch
from secrets import token_urlsafe

from ..data import firebase_store, quotation_queries
from ..data.component_queries import find_components_by_ids
from ..data.models import Component, QuotationIssuance
from .configuration import ValidationResult, resolve_configuration


DEFAULT_ASSEMBLY_CHARGE_MINOR = 250_000
MAX_PRICE_MINOR = 2**63 - 1


@dataclass(frozen=True)
class PricedComponent:
    component_id: int
    category: str
    name: str
    unit_price_minor: int


@dataclass(frozen=True)
class PriceBreakdown:
    currency: str
    items: tuple[PricedComponent, ...]
    subtotal_minor: int
    assembly_charge_minor: int
    total_minor: int


@dataclass(frozen=True)
class IssuedQuotation:
    reference: str
    created_at: str
    pricing: PriceBreakdown


class InvalidBuildError(ValueError):
    """Carry the Program A result when a build cannot be priced."""

    def __init__(self, validation: ValidationResult) -> None:
        super().__init__("The build must pass configuration validation.")
        self.validation = validation


class PriceLimitError(ValueError):
    """Raised when the combined total exceeds SQLite's integer range."""


class PriceChangedError(ValueError):
    """Carry the current price when it differs from the preview the customer reviewed."""

    def __init__(self, pricing: PriceBreakdown) -> None:
        super().__init__("The price changed. Review the updated total and save again.")
        self.pricing = pricing


def price_version(pricing: PriceBreakdown) -> str:
    """Fingerprint the itemized server price and assembly charge."""
    contents = dumps(asdict(pricing), sort_keys=True, separators=(",", ":"))
    return sha256(contents.encode("utf-8")).hexdigest()


def price_configuration(
    selections: Mapping[str, object],
    assembly_charge_minor: int,
    *,
    load_components: Callable[[Iterable[int]], Mapping[int, Component]] = find_components_by_ids,
) -> PriceBreakdown:
    """Calculate the current server-side price without saving a configuration."""
    pricing, _ = _validated_price(selections, assembly_charge_minor, load_components)
    return pricing


def issue_quotation(
    selections: Mapping[str, object],
    assembly_charge_minor: int,
    *,
    expected_price_version: str | None = None,
) -> tuple[IssuedQuotation, str]:
    """Validate and save a price snapshot, then return it with its private access token."""
    with quotation_queries.quotation_transaction():
        pricing, components = _validated_price(
            selections, assembly_charge_minor, find_components_by_ids
        )
        if expected_price_version is not None and price_version(pricing) != expected_price_version:
            raise PriceChangedError(pricing)
        access_token = token_urlsafe(32)
        issuance = quotation_queries.store_quotation(
            components,
            owner_digest=_owner_digest(access_token),
            assembly_charge_minor=pricing.assembly_charge_minor,
            total_minor=pricing.total_minor,
        )
        quote = _snapshot(issuance)
    return quote, access_token


def issue_account_quotation(
    selections: Mapping[str, object],
    assembly_charge_minor: int,
    *,
    owner_uid: str,
    expected_price_version: str | None = None,
) -> IssuedQuotation:
    reference = f"NXQ-{uuid4().hex.upper()}"

    def issue(transaction):
        pricing, parts = _validated_price(
            selections, assembly_charge_minor,
            lambda ids: firebase_store.load_components(ids, transaction),
        )
        if expected_price_version is not None and price_version(pricing) != expected_price_version:
            raise PriceChangedError(pricing)
        created_at = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
        quote = IssuedQuotation(reference, created_at, pricing)
        firebase_store.save_quotation(
            transaction, reference, owner_uid, {part.category: part.id for part in parts}, asdict(quote),
        )
        return quote

    return firebase_store.issue_transaction(issue)


def get_account_quotation(reference: str, *, uid: str, role: str) -> IssuedQuotation | None:
    raw = firebase_store.find_quotation(reference)
    if raw is None or (role != "sales" and raw["owner_uid"] != uid):
        return None
    pricing = raw["pricing"]
    return IssuedQuotation(
        reference=raw["reference"],
        created_at=raw["created_at"],
        pricing=PriceBreakdown(
            currency=pricing["currency"],
            items=tuple(PricedComponent(**item) for item in pricing["items"]),
            subtotal_minor=pricing["subtotal_minor"],
            assembly_charge_minor=pricing["assembly_charge_minor"],
            total_minor=pricing["total_minor"],
        ),
    )


def get_quotation(reference: str, access_token: str | None) -> IssuedQuotation | None:
    """Read a price snapshot only when its private token matches."""
    if access_token is None or not fullmatch(r"[A-Za-z0-9_-]{43}", access_token):
        return None
    issuance = quotation_queries.find_quotation(reference, _owner_digest(access_token))
    return _snapshot(issuance) if issuance is not None else None


def _validated_price(
    selections: Mapping[str, object],
    assembly_charge_minor: int,
    load_components: Callable[[Iterable[int]], Mapping[int, Component]],
) -> tuple[PriceBreakdown, tuple[Component, ...]]:
    selected, validation = resolve_configuration(selections, load_components=load_components)
    if not validation.valid:
        raise InvalidBuildError(validation)

    components = tuple(selected.values())
    items = tuple(
        PricedComponent(part.id, part.category, part.name, part.price_minor) for part in components
    )
    subtotal_minor = sum(item.unit_price_minor for item in items)
    total_minor = subtotal_minor + assembly_charge_minor
    if total_minor > MAX_PRICE_MINOR:
        raise PriceLimitError("The configuration exceeds the supported price limit.")

    return PriceBreakdown("KES", items, subtotal_minor, assembly_charge_minor, total_minor), components


def _snapshot(issuance: QuotationIssuance) -> IssuedQuotation:
    quotation = issuance.quotation
    items = tuple(
        PricedComponent(line.component_id, line.component.category, line.component_name, line.unit_price_minor)
        for line in sorted(quotation.items, key=lambda line: line.id)
    )
    return IssuedQuotation(
        reference=issuance.reference,
        created_at=quotation.created_at.isoformat(timespec="seconds") + "Z",
        pricing=PriceBreakdown(
            currency=quotation.currency,
            items=items,
            subtotal_minor=sum(item.unit_price_minor for item in items),
            assembly_charge_minor=issuance.assembly_charge_minor,
            total_minor=quotation.total_minor,
        ),
    )


def _owner_digest(access_token: str) -> str:
    return sha256(access_token.encode("ascii")).hexdigest()
