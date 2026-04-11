"""
Send command helpers — shared between menu.py (intent detection) and
callbacks.py (confirmation + execution).

The complete send flow:
  1. /voice/process-command (menu.py) detects "send" intent → stores pending in session
  2. /voice/confirm-send   (callbacks.py) asks "Say YES to confirm"
  3. /voice/execute-send   (callbacks.py) calls resolve_recipient_address()
                                          then NunchukService.send_bitcoin()
                                          then log_transaction()
"""

import logging

from sqlalchemy import func, select

from database import async_session
from models import Contact, TransactionLog

logger = logging.getLogger(__name__)


async def resolve_recipient_address(
    user_id: int, recipient_name: str
) -> tuple[str | None, str | None]:
    """
    Look up a contact by name (case-insensitive) and return
    (btc_address, contact_wallet_id). Either value may be None.
    Returns (None, None) if contact is not found.
    """
    async with async_session() as db:
        result = await db.execute(
            select(Contact).where(
                Contact.owner_user_id == user_id,
                func.lower(Contact.name) == recipient_name.strip().lower(),
            )
        )
        contact = result.scalar_one_or_none()

    if not contact:
        logger.warning("No contact found for user_id=%s name=%r", user_id, recipient_name)
        return None, None

    return contact.btc_address, contact.contact_wallet_id


async def log_transaction(
    *,
    user_id: int,
    tx_type: str,
    amount_sats: int,
    amount_usd: float,
    recipient_name: str,
    recipient_address: str,
    nunchuk_tx_id: str,
    status: str,
) -> None:
    """Persist a transaction record in the local audit log."""
    async with async_session() as db:
        tx_log = TransactionLog(
            user_id=user_id,
            tx_type=tx_type,
            amount_sats=amount_sats,
            amount_usd=amount_usd,
            recipient_name=recipient_name,
            recipient_address=recipient_address,
            nunchuk_tx_id=nunchuk_tx_id,
            status=status,
        )
        db.add(tx_log)
        await db.commit()
    logger.info("Logged tx for user %s: %s %s sats → %s [%s]",
                user_id, tx_type, amount_sats, recipient_name, status)
