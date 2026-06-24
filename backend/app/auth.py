"""Verify AWS Cognito id tokens (RS256 via the pool's JWKS).

Used to record who a logged-in user is. Defensive: any failure returns None (treated as anonymous).
"""
from app.config import settings

_ISS = f"https://cognito-idp.{settings.cognito_region}.amazonaws.com/{settings.cognito_user_pool_id}"
_JWKS = _ISS + "/.well-known/jwks.json"
_jwk_client = None


def _client():
    global _jwk_client
    if _jwk_client is None:
        from jwt import PyJWKClient
        _jwk_client = PyJWKClient(_JWKS)
    return _jwk_client


def verify(token: str):
    """Return {sub, email} for a valid Cognito id token, else None."""
    if not token or not settings.cognito_user_pool_id:
        return None
    try:
        import jwt
        key = _client().get_signing_key_from_jwt(token)
        claims = jwt.decode(token, key.key, algorithms=["RS256"], issuer=_ISS,
                            options={"verify_aud": False})
        aud = claims.get("aud") or claims.get("client_id")
        if aud != settings.cognito_client_id:
            return None
        return {"sub": claims.get("sub"),
                "email": claims.get("email") or claims.get("cognito:username") or ""}
    except Exception:
        return None
