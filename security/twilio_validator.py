"""
Twilio webhook signature validation as a FastAPI dependency.

Every /voice/* route should declare:
    from security.twilio_validator import validate_twilio_webhook
    from fastapi import Depends

    @router.post("/my-route", dependencies=[Depends(validate_twilio_webhook)])
    async def my_route(request: Request): ...

Set SKIP_TWILIO_VALIDATION=true in .env during local development with ngrok.
"""

import logging

from fastapi import Depends, HTTPException, Request
from twilio.request_validator import RequestValidator

from config import settings

logger = logging.getLogger(__name__)


async def validate_twilio_webhook(request: Request) -> None:
    """Raise 403 if the X-Twilio-Signature header does not match."""
    if settings.skip_twilio_validation:
        return

    signature = request.headers.get("X-Twilio-Signature", "")
    url = str(request.url)
    form = await request.form()
    post_data = dict(form)

    validator = RequestValidator(settings.twilio_auth_token)
    if not validator.validate(url, post_data, signature):
        logger.warning("Invalid Twilio signature for %s", url)
        raise HTTPException(status_code=403, detail="Invalid Twilio signature")
