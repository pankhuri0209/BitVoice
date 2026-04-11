import hashlib
from datetime import datetime, timedelta

import bcrypt

_MAX_ATTEMPTS = 3
_LOCKOUT_MINUTES = 30


def hash_pin(pin: str) -> str:
    """Return a bcrypt hash of the given PIN string."""
    return bcrypt.hashpw(pin.encode(), bcrypt.gensalt()).decode()


def verify_pin(pin: str, pin_hash: str) -> bool:
    """Return True if pin matches the stored bcrypt hash."""
    return bcrypt.checkpw(pin.encode(), pin_hash.encode())


def hash_phone(phone: str) -> str:
    """SHA-256 of an E.164 phone number. Never stored in plaintext."""
    return hashlib.sha256(phone.encode()).hexdigest()


def check_lockout(user) -> bool:
    """Return True if the account is currently locked."""
    return bool(user.locked_until and user.locked_until > datetime.utcnow())


async def increment_failed(user, db) -> None:
    """Increment the failed PIN counter and lock the account after _MAX_ATTEMPTS."""
    user.failed_pin_attempts = (user.failed_pin_attempts or 0) + 1
    if user.failed_pin_attempts >= _MAX_ATTEMPTS:
        user.locked_until = datetime.utcnow() + timedelta(minutes=_LOCKOUT_MINUTES)
    await db.commit()


async def reset_failed(user, db) -> None:
    """Clear the failed PIN counter and any active lockout."""
    user.failed_pin_attempts = 0
    user.locked_until = None
    await db.commit()
