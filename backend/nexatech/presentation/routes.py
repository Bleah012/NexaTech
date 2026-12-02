"""Routes and display labels for the web presentation layer."""

from pathlib import Path

from flask import Blueprint, render_template

_FRONTEND = Path(__file__).resolve().parents[3] / "frontend"

presentation = Blueprint(
    "presentation",
    __name__,
    template_folder=str(_FRONTEND / "templates"),
    static_folder=str(_FRONTEND / "static"),
    static_url_path="/static",
)

HARDWARE_CATEGORIES = (
    ("cpu", "Processor", "Intel and AMD"),
    ("motherboard", "Motherboard", "Intel and AMD platforms"),
    ("ram", "Memory", "DDR4 and DDR5"),
    ("storage", "Storage", "NVMe and SATA"),
    ("gpu", "Graphics card", "GeForce and Radeon"),
    ("psu", "Power supply", "450 W to 850 W"),
)


@presentation.get("/")
def home() -> str:
    """Render the NexaTech introduction and category links."""
    return render_template("index.html", categories=HARDWARE_CATEGORIES)


@presentation.get("/builder")
def builder() -> str:
    """Render the PC builder shell for the catalog and validation APIs."""
    return render_template("builder.html", categories=HARDWARE_CATEGORIES)
