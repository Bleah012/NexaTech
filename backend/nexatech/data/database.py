"""SQLAlchemy extension and SQLite connection settings."""

from contextlib import closing
from sqlite3 import Connection

from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import ConnectionPoolEntry


class Base(DeclarativeBase):
    """Base class for data-layer models."""


db = SQLAlchemy(model_class=Base)


def configure_database(app: Flask) -> None:
    """Initialize SQLite and enforce foreign keys on each connection."""
    app.config.setdefault("SQLALCHEMY_DATABASE_URI", "sqlite:///nexatech.sqlite3")
    db.init_app(app)
    with app.app_context():
        event.listen(db.engine, "connect", _enable_foreign_keys)


def _enable_foreign_keys(connection: Connection, _record: ConnectionPoolEntry) -> None:
    previous_autocommit = connection.autocommit
    connection.autocommit = True
    try:
        with closing(connection.cursor()) as cursor:
            cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        connection.autocommit = previous_autocommit
