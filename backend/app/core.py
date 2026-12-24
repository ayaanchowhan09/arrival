"""Settings, database, Supabase token verification and access checks."""
import os
from functools import lru_cache
from uuid import UUID
import jwt, psycopg
from psycopg.rows import dict_row
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer

def db():
    # One transaction per request: commits on success, rolls back on error.
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as conn:
        yield conn

def issuer():
    return os.environ["SUPABASE_URL"].rstrip("/") + "/auth/v1"

@lru_cache
def jwks():
    return jwt.PyJWKClient(issuer() + "/.well-known/jwks.json")

def signing_key(token):
    return jwks().get_signing_key_from_jwt(token).key

def current_user(cred=Depends(HTTPBearer()), conn=Depends(db, scope="function")):
    try:
        claims = jwt.decode(cred.credentials, signing_key(cred.credentials),
            algorithms=["ES256", "RS256"], audience="authenticated", issuer=issuer(),
            options={"require": ["exp", "sub"]})
        uid = UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(401, "Invalid or expired token")
    conn.execute("INSERT INTO users(id) VALUES (%s) ON CONFLICT DO NOTHING", (uid,))
    return conn.execute("SELECT * FROM users WHERE id=%s", (uid,)).fetchone()

def require_staff(conn, restaurant_id, user):
    if not conn.execute("SELECT 1 FROM restaurant_staff WHERE restaurant_id=%s AND user_id=%s",
                        (restaurant_id, user["id"])).fetchone():
        raise HTTPException(404, "Restaurant not found")
