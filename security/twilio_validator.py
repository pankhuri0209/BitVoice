"""
Twilio webhook signature validation as a FastAPI dependency.

Every /voice/* route should declare:
    from security.twilio_validator import validate_twilio_webhook
    from fastapi import Depends

    @router.post("/my-route", dependencies=[Depends(validate_twilio_webhook)])
    async def my_route(request: Request): ...

Set SKIP_TWILIO_VALIDATION=true in .env during local development with ngrok.

IMPORTANT — reverse-proxy URL matching:
Twilio signs the *public* URL (e.g. https://myapp.railway.app/voice/incoming).
Behind a reverse proxy the internal request arrives as http://..., so
`str(request.url)` would not match. We reconstruct the URL using BASE_URL
from settings so the scheme and host always match what Twilio used.
"""

import logging
from urllib.parse import urlparse, urlunparse

from fastapi import HTTPException, Request
from twilio.request_validator import RequestValidator

from config import settings

logger = logging.getLogger(__name__)


def _public_url(request: Request) -> str:
    """
    Build the URL exactly as Twilio signed it.

    Uses BASE_URL from settings for scheme + host so that the validator
    works correctly whether the app is behind a TLS-terminating reverse proxy
    or accessed directly.
    """
    base = urlparse(str(settings.base_url))
    req = request.url
    # Keep path and query from the actual request; scheme+host from BASE_URL.
    url = urlunparse((
        base.scheme,
        base.netloc,
        req.path,
        "",
        req.query,
        "",
    ))
    return url


async def validate_twilio_webhook(request: Request) -> None:
    """Raise 403 if the X-Twilio-Signature header does not match."""
    if settings.skip_twilio_validation:
        return

    signature = request.headers.get("X-Twilio-Signature", "")
    url = _public_url(request)
    form = await request.form()
    post_data = dict(form)

    validator = RequestValidator(settings.twilio_auth_token)
    if not validator.validate(url, post_data, signature):
        logger.warning("Invalid Twilio signature for %s", url)
        raise HTTPException(status_code=403, detail="Invalid Twilio signature")
