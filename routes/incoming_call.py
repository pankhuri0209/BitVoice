"""
POST /voice/incoming — Twilio entry point for every inbound call.

Routing logic:
  new user            → /voice/register-welcome
  locked account      → friendly error + hangup
  pending_invite      → tell user to accept Nunchuk app invite + hangup
  pending_finalize    → try to finalize wallet; if not ready, hang up
  active              → /voice/gather-pin
"""

import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from twilio.twiml.voice_response import VoiceResponse

from database import async_session
from models import User
from security.pin import check_lockout, hash_phone
from security.twilio_validator import validate_twilio_webhook
from services.nunchuk import NunchukError, check_sandbox_ready, finalize_wallet
from session_store import set_session
from utils import twiml_response

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/incoming", dependencies=[Depends(validate_twilio_webhook)])
async def incoming_call(request: Request):
    form = await request.form()
    from_number = str(form.get("From", ""))
    call_sid = str(form.get("CallSid", ""))

    phone_hash = hash_phone(from_number)
    response = VoiceResponse()

    async with async_session() as db:
        result = await db.execute(select(User).where(User.phone_hash == phone_hash))
        user = result.scalar_one_or_none()

    # ── New caller ────────────────────────────────────────────────────────────
    if user is None:
        response.redirect("/voice/register-welcome")
        return twiml_response(response)

    # ── Locked account ────────────────────────────────────────────────────────
    if check_lockout(user):
        response.say(
            "Your account is locked. ... Please try again later.",
            voice="Polly.Matthew",
        )
        response.hangup()
        return twiml_response(response)

    # ── Waiting for user to accept Nunchuk invite (or already accepted) ────────
    # Both "pending_invite" and "pending_finalize" attempt the same check:
    # if all key slots are filled the sandbox can be finalised into a live wallet.
    # "pending_finalize" is kept as a valid status for wallets seeded directly,
    # but the registration flow lands users in "pending_invite" and we must
    # detect acceptance here rather than requiring a manual status update.
    if user.wallet_status in ("pending_invite", "pending_finalize"):
        try:
            ready = await check_sandbox_ready(user.nunchuk_sandbox_id)
            if ready:
                wallet_id = await finalize_wallet(user.nunchuk_sandbox_id)
                async with async_session() as db:
                    result = await db.execute(select(User).where(User.phone_hash == phone_hash))
                    u = result.scalar_one_or_none()
                    u.nunchuk_wallet_id = wallet_id
                    u.wallet_status = "active"
                    await db.commit()
                logger.info("Wallet finalised for %s → %s", phone_hash[:8], wallet_id)
                # Fall through to PIN auth below with the now-active wallet.
            else:
                # User hasn't accepted the Nunchuk invite yet.
                response.say(
                    "Your wallet is not ready yet. ... "
                    "Please check your email and accept the wallet invite in the Nunchuk app, "
                    "then call back.",
                    voice="Polly.Matthew",
                )
                response.hangup()
                return twiml_response(response)
        except NunchukError:
            logger.exception("Error finalising wallet for %s", phone_hash[:8])
            response.say(
                "Something went wrong setting up your wallet. ... Please try again later.",
                voice="Polly.Matthew",
            )
            response.hangup()
            return twiml_response(response)

    # ── Active wallet — go to PIN auth ────────────────────────────────────────
    set_session(call_sid, {
        "user_id": user.id,
        "phone": from_number,
        "phone_hash": phone_hash,
    })
    response.redirect("/voice/gather-pin")
    return twiml_response(response)
