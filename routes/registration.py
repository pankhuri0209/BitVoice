"""
New-user registration flow.

POST /voice/register-welcome    — prompt for PIN
POST /voice/register-set-pin    — store first PIN entry
POST /voice/register-confirm-pin — verify PIN match, prompt for email
POST /voice/register-email      — transcribe email, create wallet, send SMS

This flow does NOT require Twilio signature validation on every step because
the first request to /register-welcome is already validated, and all
subsequent hops are TwiML-driven redirects from Twilio.
"""

import logging

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from twilio.twiml.voice_response import Gather, VoiceResponse

from database import async_session
from models import User
from security.pin import hash_phone, hash_pin
from security.twilio_validator import validate_twilio_webhook
from services.nunchuk import create_user_wallet
from services.sms import send_sms
from services.voice_nlu import clean_email, transcribe_audio
from session_store import clear_session, get_session, set_session, update_session
from utils import twiml_response

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/register-welcome", dependencies=[Depends(validate_twilio_webhook)])
async def register_welcome(request: Request):
    form = await request.form()
    call_sid = str(form.get("CallSid", ""))

    # Initialise a blank registration session
    set_session(call_sid, {})

    response = VoiceResponse()
    gather = Gather(
        num_digits=6,
        action="/voice/register-set-pin",
        finish_on_key="#",
        timeout=15,
    )
    gather.say(
        "Welcome to BitVoice! ... Let's set up your Bitcoin wallet. "
        "Please enter a 6 digit PIN followed by the pound key.",
        voice="Polly.Matthew",
    )
    response.append(gather)
    return twiml_response(response)


@router.post("/register-set-pin", dependencies=[Depends(validate_twilio_webhook)])
async def register_set_pin(request: Request):
    form = await request.form()
    call_sid = str(form.get("CallSid", ""))
    digits = str(form.get("Digits", ""))

    update_session(call_sid, {"temp_pin": digits})

    response = VoiceResponse()
    gather = Gather(
        num_digits=6,
        action="/voice/register-confirm-pin",
        finish_on_key="#",
        timeout=15,
    )
    gather.say("Please enter your PIN again to confirm.", voice="Polly.Matthew")
    response.append(gather)
    return twiml_response(response)


@router.post("/register-confirm-pin", dependencies=[Depends(validate_twilio_webhook)])
async def register_confirm_pin(request: Request):
    form = await request.form()
    call_sid = str(form.get("CallSid", ""))
    digits = str(form.get("Digits", ""))

    session = get_session(call_sid) or {}
    temp_pin = session.get("temp_pin", "")

    response = VoiceResponse()

    if not digits or digits != temp_pin:
        response.say("PINs don't match. ... Let's try again.", voice="Polly.Matthew")
        response.redirect("/voice/register-welcome")
        return twiml_response(response)

    response.say(
        "Great! ... Now I need your email address for wallet setup. "
        "Please say your email address after the beep.",
        voice="Polly.Matthew",
    )
    response.record(action="/voice/register-email", max_length=10, play_beep=True)
    return twiml_response(response)


@router.post("/register-email", dependencies=[Depends(validate_twilio_webhook)])
async def register_email(request: Request):
    form = await request.form()
    call_sid = str(form.get("CallSid", ""))
    from_number = str(form.get("From", ""))
    recording_url = str(form.get("RecordingUrl", ""))

    session = get_session(call_sid) or {}
    temp_pin = session.get("temp_pin", "")

    response = VoiceResponse()

    try:
        # 1. Transcribe the spoken email
        raw_transcript = await transcribe_audio(recording_url + ".wav")
        email = await clean_email(raw_transcript)
        logger.info("Registration email: %r → %r", raw_transcript, email)

        phone_hash = hash_phone(from_number)
        pin_hash = hash_pin(temp_pin)

        # 2. Persist the user record
        async with async_session() as db:
            user = User(
                phone_hash=phone_hash,
                pin_hash=pin_hash,
                email=email,
                wallet_status="pending_invite",
            )
            db.add(user)
            await db.commit()
            await db.refresh(user)
            user_id = user.id

        # 3. Create the Nunchuk 2-of-3 sandbox wallet and send the invite
        wallet_data = await create_user_wallet(email)

        async with async_session() as db:
            result = await db.execute(select(User).where(User.id == user_id))
            u = result.scalar_one_or_none()
            u.nunchuk_sandbox_id = wallet_data["sandbox_id"]
            u.agent_key_xfp = wallet_data["agent_xfp"]
            await db.commit()

        # 4. SMS the user with onboarding instructions
        await send_sms(
            from_number,
            "BitVoice: Your wallet is being set up!\n"
            "1. Install the Nunchuk app: nunchuk.io\n"
            "2. Check your email for a wallet invite\n"
            "3. Accept the invite in the app\n"
            "4. Call back when done!",
        )

        response.say(
            "Your account is created! ... "
            "I've sent you a text message with setup instructions. "
            "Install the Nunchuk app, accept the wallet invite from your email, "
            "and call back when you're ready. ... Goodbye!",
            voice="Polly.Matthew",
        )

    except Exception:
        logger.exception("Registration error for %s", from_number)
        response.say(
            "Something went wrong. ... Please call back and try again.",
            voice="Polly.Matthew",
        )

    response.hangup()
    clear_session(call_sid)
    return twiml_response(response)
