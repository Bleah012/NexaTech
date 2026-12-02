"""Same-origin Firebase sign-in and browser session routes."""

from flask import Blueprint, abort, current_app, g, jsonify, render_template, request

from ..application.identity import SignInRejected, SignInUnavailable, authenticate, resolve_identity


authentication = Blueprint("authentication", __name__)
_COOKIE = "nexatech_firebase_id"


def firebase_mode() -> bool:
    return bool(current_app.config.get("FIREBASE_PROJECT_ID"))


def current_identity() -> dict | None:
    if not firebase_mode():
        return None
    if "nexatech_identity" not in g:
        token = request.cookies.get(_COOKIE)
        g.nexatech_identity = resolve_identity(token) if token else None
    return g.nexatech_identity


def identity_context() -> dict:
    return {"firebase_mode": firebase_mode(), "firebase_identity": current_identity()}


@authentication.get("/sign-in")
def sign_in_page():
    if not firebase_mode():
        abort(404)
    return render_template("sign_in.html")


@authentication.post("/api/session")
def sign_in():
    if not firebase_mode():
        abort(404)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not all(
        isinstance(payload.get(field), str) and 0 < len(payload[field]) <= 320
        for field in ("email", "password")
    ):
        return jsonify(message="Enter an email address and password."), 400
    try:
        token = authenticate(payload["email"].strip(), payload["password"])
        if resolve_identity(token) is None:
            raise SignInRejected("This account has no recognized NexaTech role.")
    except SignInRejected as error:
        return jsonify(message=str(error)), 401
    except SignInUnavailable as error:
        return jsonify(message=str(error)), 503

    response = jsonify(signed_in=True)
    response.headers["Cache-Control"] = "private, no-store"
    response.set_cookie(
        _COOKIE, token, max_age=3600, path="/", httponly=True,
        secure=request.is_secure, samesite="Strict",
    )
    return response


@authentication.post("/api/session/end")
def sign_out():
    if not firebase_mode():
        abort(404)
    if not request.is_json:
        return jsonify(message="Send a JSON request to sign out."), 400
    response = jsonify(signed_in=False)
    response.headers["Cache-Control"] = "private, no-store"
    response.delete_cookie(_COOKIE, path="/", secure=request.is_secure, httponly=True, samesite="Strict")
    return response
