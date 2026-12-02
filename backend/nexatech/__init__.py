"""Flask application composition for NexaTech Systems."""

from collections.abc import Mapping
from pathlib import Path

from flask import Flask

from .application.pricing import DEFAULT_ASSEMBLY_CHARGE_MINOR, MAX_PRICE_MINOR
from .data.cli import catalog
from .data.database import configure_database
from .data.firebase_store import configure_firebase
from .presentation.authentication import authentication, identity_context
from .data.firebase_cli import firebase_commands
from .presentation.api import hardware_api
from .presentation.quotations import quotations
from .presentation.routes import presentation


def create_app(config: Mapping[str, object] | None = None) -> Flask:
    """Create the Flask app, initialize its data layer, and register routes."""
    root = Path(__file__).resolve().parents[2]
    app = Flask(__name__, static_folder=None, instance_path=str(root / "instance"))
    app.config["ASSEMBLY_CHARGE_MINOR"] = DEFAULT_ASSEMBLY_CHARGE_MINOR
    app.config.from_prefixed_env(prefix="NEXATECH")
    if config is not None:
        app.config.update(config)

    assembly_charge = app.config["ASSEMBLY_CHARGE_MINOR"]
    if type(assembly_charge) is not int or not 0 <= assembly_charge <= MAX_PRICE_MINOR:
        raise ValueError("ASSEMBLY_CHARGE_MINOR must be a nonnegative integer in KES minor units.")

    if app.config.get("FIREBASE_PROJECT_ID"):
        configure_firebase(app)
        app.cli.add_command(firebase_commands)
    else:
        configure_database(app)
        app.cli.add_command(catalog)
    app.register_blueprint(authentication)
    app.context_processor(identity_context)
    app.register_blueprint(presentation)
    app.register_blueprint(hardware_api)
    app.register_blueprint(quotations)
    return app
