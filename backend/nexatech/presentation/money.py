"""Render integer Kenyan shilling minor units for the web presentation layer."""


def format_kes(amount_minor: int) -> str:
    shillings, cents = divmod(amount_minor, 100)
    return f"KSh {shillings:,}.{cents:02d}"
