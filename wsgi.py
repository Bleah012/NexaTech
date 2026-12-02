"""WSGI entry point for the NexaTech Flask application."""

from backend.nexatech import create_app

app = create_app()
