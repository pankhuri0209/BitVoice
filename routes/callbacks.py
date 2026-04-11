"""
Send confirmation routes.

POST /voice/confirm-send  — ask user to say YES / NO via speech
POST /voice/execute-send  — resolve contact, convert amount, broadcast tx
"""

import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from twilio.twiml.voice_response import Gather, VoiceResponse

from database import async_session
from models import Contact, TransactionLog, User
from routes.commands.send import log_transaction, resolve_recipient_address
from security.twilio_validator import validate_twilio_webhook
from services.nunchuk import NunchukError, NunchukService
from services.sms import send_sms
from session_store import get_session, update_session
from utils import twiml_response

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/confirm-send", dependencies=[Depends(validate_twilio_webhook)])
async def confirm_send(request: Request):
    form = await request.form()
    call_sid = str(form.get("CallSid", ""))

    session = get_session(call_sid)
    response = VoiceResponse()

    if not session or not session.get("pending"):
        response.say("Something went wrong. ... Please try again.", voice="Polly.Matthew")
        response.redirect("/voice/main-menu")
        return twiml_response(response)

    pending = session["pending"]
    amount = pending["amount"]
    currency = pending["currency"]
    recipient = pending["recipient"]

    gather = Gather(
        input="speech",
        action="/voice/execute-send",
        speech_timeout="3",
        language="en-US",
    )
    gather.say(
        f"You are sending {amount} {currency} to {recipient}. ... "
        "Say YES to confirm or NO to cancel.",
        voice="Polly.Matthew",
    )
    response.append(gather)
    # Fallback if no speech detected
    response.say("I didn't catch that. ... Transaction cancelled.", voice="Polly.Matthew")
    response.redirect("/voice/main-menu")
    return twiml_response(response)


@router.post("/execute-send", dependencies=[Depends(validate_twilio_webhook)])
async def execute_send(request: Request):
    form = await request.form()
    call_sid = str(form.get("CallSid", ""))
    speech_result = str(form.get("SpeechResult", "")).lower()

    session = get_session(call_sid)
    response = VoiceResponse()

    if not session or not session.get("pending"):
        response.say("Session expired.", voice="Polly.Matthew")
        response.redirect("/voice/main-menu")
        return twiml_response(response)

    # ── Cancelled ──────────────────────────────────────────────────────────────
    if "yes" not in speech_result:
        response.say("Transaction cancelled.", voice="Polly.Matthew")
        update_session(call_sid, {"pending": None})
        response.redirect("/voice/main-menu")
        return twiml_response(response)

    pending = session["pending"]
    phone = session.get("phone", "")

    async with async_session() as db:
        result = await db.execute(select(User).where(User.id == session["user_id"]))
        user = result.scalar_one_or_none()

    if not user:
        response.say("Account not found. ... Please call again.", voice="Polly.Matthew")
        response.hangup()
        return twiml_response(response)

    try:
        nunchuk = NunchukService(user.nunchuk_wallet_id, user.agent_key_xfp)

        # 1. Resolve the recipient to a Bitcoin address
        btc_address, contact_wallet_id = await resolve_recipient_address(
            user.id, pending["recipient"]
        )

        if contact_wallet_id:
            recipient_nunchuk = NunchukService(contact_wallet_id, "")
            recipient_address = await recipient_nunchuk.get_receive_address()
        elif btc_address:
            recipient_address = btc_address
        else:
            response.say(
                f"I couldn't find {pending['recipient']} in your contacts. ... "
                "Please add them first.",
                voice="Polly.Matthew",
            )
            update_session(call_sid, {"pending": None})
            response.redirect("/voice/main-menu")
            return twiml_response(response)

        # 2. Convert amount → satoshis
        amount_sats = int(await nunchuk.convert_currency(
            float(pending["amount"]), pending["currency"], "sat"
        ))

        # 3. Resolve amount_usd for logging
        if pending["currency"].upper() == "USD":
            amount_usd = float(pending["amount"])
        else:
            amount_usd = await nunchuk.convert_currency(amount_sats, "sat", "USD")

        # 4. Execute the send (create → sign → broadcast)
        result = await nunchuk.send_bitcoin(recipient_address, amount_sats)

        if result["status"] == "sent":
            fee_sats = result.get("fee_sats", 0)
            fee_usd = await nunchuk.convert_currency(fee_sats, "sat", "USD")

            response.say(
                f"Sent! ... {pending['amount']} {pending['currency']} "
                f"to {pending['recipient']}. ... "
                f"Fee was about {fee_usd:.2f} dollars.",
                voice="Polly.Matthew",
            )

            if phone:
                await send_sms(
                    phone,
                    f"BitVoice: Sent {pending['amount']} {pending['currency']} "
                    f"to {pending['recipient']}. "
                    f"TX: {result['tx_id'][:8]}... "
                    f"Fee: ~${fee_usd:.2f}",
                )

            await log_transaction(
                user_id=user.id,
                tx_type="send",
                amount_sats=amount_sats,
                amount_usd=amount_usd,
                recipient_name=pending["recipient"],
                recipient_address=recipient_address,
                nunchuk_tx_id=result["tx_id"],
                status="broadcast",
            )

        elif result["status"] == "needs_approval":
            response.say(
                "This transaction needs your approval. ... "
                "Please open the Nunchuk app to sign it.",
                voice="Polly.Matthew",
            )
            await log_transaction(
                user_id=user.id,
                tx_type="send",
                amount_sats=amount_sats,
                amount_usd=amount_usd,
                recipient_name=pending["recipient"],
                recipient_address=recipient_address,
                nunchuk_tx_id=result.get("tx_id", ""),
                status="pending_approval",
            )

    except NunchukError:
        logger.exception("Nunchuk error during send for user %s", user.id)
        response.say("Something went wrong. ... Please try again.", voice="Polly.Matthew")
    except Exception:
        logger.exception("Unexpected error during send for user %s", user.id)
        response.say("Something went wrong. ... Please try again.", voice="Polly.Matthew")

    update_session(call_sid, {"pending": None})
    response.redirect("/voice/main-menu")
    return twiml_response(response)
