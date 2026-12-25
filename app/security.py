import asyncio
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from pydantic import SecretStr

from app.config import settings

hasher = PasswordHash.recommended()
dummy_hash = hasher.hash(secrets.token_urlsafe(32))


async def hash_password(password: SecretStr) -> str:
    plain_password = password.get_secret_value()

    # Hashing is slow and CPU-heavy, so run it in a worker thread
    # to avoid blocking the event loop
    return await asyncio.to_thread(hasher.hash, plain_password)  # when using thread the 1st argument is the function and the rest are its arguments

# argon2 is deliberately slow so if we directly return a false it can help attackers find about the the email or password that exists
# based on the timing of return hence we still check its hash but return a false

async def verify_password(password: SecretStr, stored_hash: str | None) -> bool:
    plain_password = password.get_secret_value()

    if stored_hash is None:
        # Do the same work as a real check, so response time
        # doesn't reveal whether the account exists
        await asyncio.to_thread(hasher.verify, plain_password, dummy_hash)
        return False

    return await asyncio.to_thread(hasher.verify, plain_password, stored_hash)

def create_access_token(
    user_id: UUID,
    *,
    expires_at: datetime
)-> str:   # why sync here and not async JWT generation using HS256 is a lightweight, synchronous operation. It doesn't involve database queries or network requests.
    
    payload = {
        "sub": str(user_id),
        "exp": expires_at
    }

    token = jwt.encode(
        payload,
        settings.secret_key.get_secret_value(),
        algorithm=settings.algorithm
    )

    return token


def decode_access_token(token: str) -> UUID | None:
    try:
        payload = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[settings.algorithm],
            options={"require": ["sub", "exp"]}
        )

        return UUID(payload["sub"])

    except (jwt.InvalidTokenError, ValueError):
        return None


# Generate Refresh Token
def generate_refresh_token() -> str:
    return secrets.token_urlsafe(32)

# Hash Refresh Token
def hash_refresh_token(token: str)->str:
    return hashlib.sha256(token.encode()).hexdigest()

# Calculate expire time of refresh tokens
def refresh_token_expires_at(created_at: datetime, now: datetime) -> datetime:

    sliding_expiry = now + timedelta(
        days=settings.refresh_token_expire_days
    )

    absolute_expiry = created_at + timedelta(
        days=settings.session_max_age_days
    )

    return min(sliding_expiry, absolute_expiry)