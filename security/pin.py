import hashlib
from datetime import datetime

import bcrypt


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
