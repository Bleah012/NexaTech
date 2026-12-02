"""Application policy for Firebase-authenticated NexaTech identities."""

from ..data.firebase_identity import SignInRejected, SignInUnavailable, sign_in, verify

ROLES = ("customer", "sales", "administrator")


def authenticate(email: str, password: str) -> str:
    return sign_in(email, password)


def resolve_identity(token: str) -> dict | None:
    claims = verify(token)
    if claims is None:
        return None
    role = claims.get("role", "customer")
    if role not in ROLES:
        return None
    return {"uid": claims["uid"], "role": role}
