"""
Main IVR menu routes.

POST /voice/main-menu     — present the command menu, record user speech
POST /voice/process-command — STT + GPT intent routing
"""

import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from twilio.twiml.voice_response import VoiceResponse

from database import async_session
from models import User
from routes.commands.balance import handle_balance
from routes.commands.history import handle_history
from routes.commands.receive import handle_receive
from security.twilio_validator import validate_twilio_webhook
from services.voice_nlu import parse_intent, transcribe_audio
from session_store import get_session, update_session
from utils import twiml_response

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/main-menu", dependencies=[Depends(validate_twilio_webhook)])
async def main_menu(request: Request):
    response = VoiceResponse()
    response.say(
        "What would you like to do? ... "
        "You can say... check balance... send money... "
        "receive money... or transaction history.",
        voice="Polly.Matthew",
    )
    response.record(
        action="/voice/process-command",
        max_length=10,
        play_beep=False,
        trim="trim-silence",
    )
    # Fallback if recording is empty / times out
    response.say("I didn't catch that.", voice="Polly.Matthew")
    response.redirect("/voice/main-menu")
    return twiml_response(response)


@router.post("/process-command", dependencies=[Depends(validate_twilio_webhook)])
async def process_command(request: Request):
    form = await request.form()
    call_sid = str(form.get("CallSid", ""))
    recording_url = str(form.get("RecordingUrl", ""))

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
        response.say("Account error. ... Please call again.", voice="Polly.Matthew")
        response.hangup()
        return twiml_response(response)

    try:
        transcript = await transcribe_audio(recording_url + ".wav")
        logger.info("[%s] Transcript: %r", call_sid[:8], transcript)

        if not transcript.strip():
            response.say("I didn't catch that. ... Please try again.", voice="Polly.Matthew")
            response.redirect("/voice/main-menu")
            return twiml_response(response)

        parsed = await parse_intent(transcript)
        intent = parsed.get("intent", "unknown")
        logger.info("[%s] Intent: %s | parsed: %s", call_sid[:8], intent, parsed)

        # ── Route by intent ────────────────────────────────────────────────────

        if intent == "balance":
            return await handle_balance(user)

        elif intent == "send":
            amount = parsed.get("amount")
            currency = parsed.get("currency") or "USD"
            recipient = parsed.get("recipient")

            if not amount or not recipient:
                response.say(
                    "I need both an amount and a recipient. ... Please try again.",
                    voice="Polly.Matthew",
                )
                response.redirect("/voice/main-menu")
                return twiml_response(response)

            update_session(call_sid, {
                "pending": {
                    "amount": amount,
                    "currency": currency,
                    "recipient": recipient,
                }
            })
            response.redirect("/voice/confirm-send")

        elif intent == "receive":
            return await handle_receive(user, session.get("phone", ""))

        elif intent == "history":
            return await handle_history(user)

        else:
            response.say(
                "I didn't understand that. ... "
                "You can say check balance, send money, receive money, or history.",
                voice="Polly.Matthew",
            )
            response.redirect("/voice/main-menu")

    except Exception:
        logger.exception("[%s] Error processing voice command", call_sid[:8])
        response.say(
            "Something went wrong. ... Please try again.",
            voice="Polly.Matthew",
        )
        response.redirect("/voice/main-menu")

    return twiml_response(response)
