"""Firebase Authentication provider with privileged custom-claim management."""

from os import environ

from firebase_admin import auth
from flask import current_app
import requests

from .firebase_store import firebase_app


class SignInRejected(ValueError):
    """Firebase rejected the submitted credentials."""


class SignInUnavailable(RuntimeError):
    """The Firebase Authentication service was not available."""


def sign_in(email, password):
    emulator = environ.get("FIREBASE_AUTH_EMULATOR_HOST")
    if emulator:
        endpoint = f"http://{emulator}/identitytoolkit.googleapis.com/v1/accounts:signInWithPassword"
        key = "demo-nexatech"
    else:
        endpoint = "https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword"
        key = current_app.config.get("FIREBASE_WEB_API_KEY")
        if not key:
            raise SignInUnavailable("Set the Firebase Web API key before enabling sign-in.")
    try:
        response = requests.post(
            endpoint, params={"key": key}, timeout=8,
            json={"email": email, "password": password, "returnSecureToken": True},
        )
    except requests.RequestException as exc:
        raise SignInUnavailable("Firebase Authentication could not be reached.") from exc
    if response.status_code == 400:
        raise SignInRejected("The email or password was not accepted.")
    if not response.ok:
        raise SignInUnavailable("Firebase Authentication could not complete sign-in.")
    return response.json()["idToken"]


def verify(id_token):
    try:
        return auth.verify_id_token(id_token, app=firebase_app(), check_revoked=True)
    except (ValueError, auth.InvalidIdTokenError, auth.UserDisabledError, auth.UserNotFoundError):
        return None


def create_user(email, password):
    return auth.create_user(email=email, password=password, app=firebase_app())


def set_role(email, role):
    app = firebase_app()
    user = auth.get_user_by_email(email, app=app)
    auth.set_custom_user_claims(user.uid, (user.custom_claims or {}) | {"role": role}, app=app)
    return user.uid
