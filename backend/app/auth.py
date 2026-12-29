"""Who is calling? The dashboard signs in with Supabase and sends the access token with each protected request.
We ask Supabase whether the token is valid. The role is read from app_metadata, which a user cannot change.
Roles: public (not signed in, or no role set), operator, admin."""
import hmac
import json
import time
import urllib.error
import urllib.request

from fastapi import Depends, Header, HTTPException

from . import config

STAFF = ("operator", "admin")
CACHE_S = 60  # a checked token is remembered this long, so dragging the simulation slider does not ask every time
_cache: dict = {}


def fetch_user(token: str) -> dict:
    """The Supabase user behind this token. 401 if Supabase refuses it, 503 if Supabase cannot be asked."""
    request = urllib.request.Request(
        f"{config.SUPABASE_URL}/auth/v1/user",
        headers={"apikey": config.SUPABASE_PUBLISHABLE_KEY, "Authorization": f"Bearer {token}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=6) as response:
            return json.load(response)
    except urllib.error.HTTPError as e:
        if e.code in (400, 401, 403, 404):
            raise HTTPException(status_code=401, detail="sign-in is not valid or has expired")
        raise HTTPException(status_code=503, detail="the sign-in service is not available, try again shortly")
    except (OSError, ValueError):
        raise HTTPException(status_code=503, detail="the sign-in service is not available, try again shortly")


def current_user(authorization: str | None = Header(None)) -> dict:
    """{email, role} of the signed-in caller, or 401."""
    scheme, _, token = (authorization or "").partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token or not token.isascii() or " " in token:
        raise HTTPException(status_code=401, detail="sign in first")
    cached = _cache.get(token)
    if cached and cached[0] > time.monotonic():
        return cached[1]
    found = fetch_user(token)
    role = (found.get("app_metadata") or {}).get("role")
    user = {"email": found.get("email"), "role": role if role in STAFF else "public"}
    if len(_cache) >= 100:
        _cache.clear()
    _cache[token] = (time.monotonic() + CACHE_S, user)
    return user


def require_staff(user: dict = Depends(current_user)) -> dict:
    """Operators and admins only."""
    if user["role"] not in STAFF:
        raise HTTPException(status_code=403, detail="only an operator or admin may do this")
    return user


def require_admin(user: dict = Depends(current_user)) -> dict:
    """Admins only."""
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="only an admin may do this")
    return user


def require_upload(x_ingest_key: str | None = Header(None), authorization: str | None = Header(None)) -> dict | None:
    """Uploading readings: a program with the secret INGEST_KEY, or a signed-in admin."""
    if config.INGEST_KEY and x_ingest_key and hmac.compare_digest(x_ingest_key.encode(), config.INGEST_KEY.encode()):
        return None  # a program, not a person: nothing to put in the audit log
    user = current_user(authorization)
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="only an admin may upload readings")
    return user
