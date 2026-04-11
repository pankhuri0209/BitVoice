"""Handle the "receive money" voice intent."""

import logging

from fastapi.responses import Response
from twilio.twiml.voice_response import VoiceResponse

from services.nunchuk import NunchukError, NunchukService
from services.sms import send_sms
from utils import twiml_response

logger = logging.getLogger(__name__)


async def handle_receive(user, phone: str) -> Response:
    """
    Generate a fresh receive address and SMS it to the caller.
    Bitcoin addresses can't be spoken aloud, so SMS is the only practical channel.
    """
    response = VoiceResponse()
    try:
        nunchuk = NunchukService(user.nunchuk_wallet_id, user.agent_key_xfp)
        address = await nunchuk.get_receive_address()

        if phone:
            await send_sms(
                phone,
                f"BitVoice: Your receiving address:\n{address}\n\n"
                "Share this with whoever is sending you Bitcoin.",
            )

        response.say(
            "I've sent your Bitcoin receiving address to your phone via text message. ... "
            "Share it with whoever is sending you money.",
            voice="Polly.Matthew",
        )
    except NunchukError:
        logger.exception("Nunchuk error fetching receive address for user %s", user.id)
        response.say(
            "Something went wrong getting your address. ... Please try again.",
            voice="Polly.Matthew",
        )
    except Exception:
        logger.exception("Unexpected error in receive handler for user %s", user.id)
        response.say("Something went wrong. ... Please try again.", voice="Polly.Matthew")

    response.redirect("/voice/main-menu")
    return twiml_response(response)
