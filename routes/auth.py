"""
PIN authentication routes.

POST /voice/gather-pin  — prompt for PIN via Twilio Gather
POST /voice/verify-pin  — verify PIN, apply lockout on repeated failure
"""

import logging
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from twilio.twiml.voice_response import Gather, VoiceResponse

from database import async_session
from models import User
from security.pin import check_lockout, verify_pin
from security.twilio_validator import validate_twilio_webhook
from session_store import get_session
from utils import twiml_response

logger = logging.getLogger(__name__)
router = APIRouter()

_MAX_ATTEMPTS = 3
_LOCKOUT_MINUTES = 30


@router.post("/gather-pin", dependencies=[Depends(validate_twilio_webhook)])
async def gather_pin(request: Request):
    response = VoiceResponse()
    gather = Gather(
        num_digits=6,
        action="/voice/verify-pin",
        finish_on_key="#",
        timeout=15,
    )
    gather.say(
        "Welcome to BitVoice. ... "
        "Please enter your 6 digit PIN followed by the pound key.",
        voice="Polly.Matthew",
    )
    response.append(gather)
    # Fallback if user does nothing
    response.say("I didn't receive your PIN.", voice="Polly.Matthew")
    response.redirect("/voice/gather-pin")
    return twiml_response(response)


@router.post("/verify-pin", dependencies=[Depends(validate_twilio_webhook)])
async def verify_pin_route(request: Request):
    form = await request.form()
    call_sid = str(form.get("CallSid", ""))
    digits = str(form.get("Digits", ""))

    session = get_session(call_sid)
    response = VoiceResponse()

    if not session:
        response.say("Session expired. ... Please call again.", voice="Polly.Matthew")
        response.hangup()
        return twiml_response(response)

    async with async_session() as db:
        result = await db.execute(select(User).where(User.id == session["user_id"]))
        user = result.scalar_one_or_none()

        if not user:
            response.say("Account not found. ... Please call again.", voice="Polly.Matthew")
            response.hangup()
            return twiml_response(response)

        if check_lockout(user):
            response.say(
                "Your account is locked. ... Please try again later.",
                voice="Polly.Matthew",
            )
            response.hangup()
            return twiml_response(response)

        if verify_pin(digits, user.pin_hash):
            # ── Correct PIN ───────────────────────────────────────────────────
            user.failed_pin_attempts = 0
            user.locked_until = None
            await db.commit()
            response.redirect("/voice/main-menu")
        else:
            # ── Wrong PIN ─────────────────────────────────────────────────────
            user.failed_pin_attempts = (user.failed_pin_attempts or 0) + 1

            if user.failed_pin_attempts >= _MAX_ATTEMPTS:
                user.locked_until = datetime.utcnow() + timedelta(minutes=_LOCKOUT_MINUTES)
                await db.commit()
                response.say(
                    f"Too many wrong attempts. ... "
                    f"Account locked for {_LOCKOUT_MINUTES} minutes.",
                    voice="Polly.Matthew",
                )
                response.hangup()
            else:
                remaining = _MAX_ATTEMPTS - user.failed_pin_attempts
                await db.commit()
                response.say(
                    f"Wrong PIN. ... {remaining} attempts remaining.",
                    voice="Polly.Matthew",
                )
                response.redirect("/voice/gather-pin")

    return twiml_response(response)
