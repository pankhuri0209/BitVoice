"""SMS helper — thin async wrapper around Twilio Messages API."""

import asyncio
import logging

from twilio.rest import Client

from config import settings

logger = logging.getLogger(__name__)

_client = Client(settings.twilio_account_sid, settings.twilio_auth_token)


async def send_sms(to: str, body: str) -> None:
    """Send an SMS via Twilio. Dispatches the blocking SDK call to a thread."""
    try:
        await asyncio.to_thread(
            _client.messages.create,
            body=body,
            from_=settings.twilio_phone_number,
            to=to,
        )
        logger.info("SMS sent to %s", to)
    except Exception:
        logger.exception("Failed to send SMS to %s", to)
