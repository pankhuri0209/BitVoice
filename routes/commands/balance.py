"""Handle the "check balance" voice intent."""

import logging

from fastapi.responses import Response
from twilio.twiml.voice_response import VoiceResponse

from services.nunchuk import NunchukError, NunchukService
from utils import twiml_response

logger = logging.getLogger(__name__)


async def handle_balance(user) -> Response:
    """Speak the user's confirmed + unconfirmed balance in sats and USD."""
    response = VoiceResponse()
    try:
        nunchuk = NunchukService(user.nunchuk_wallet_id, user.agent_key_xfp)
        balance = await nunchuk.get_balance()
        total_sats = balance["confirmed_sats"] + balance["unconfirmed_sats"]
        usd = await nunchuk.convert_currency(total_sats, "sat", "USD")

        response.say(
            f"Your balance is {total_sats:,} satoshis. ... "
            f"That is about {usd:.2f} dollars.",
            voice="Polly.Matthew",
        )
    except NunchukError:
        logger.exception("Nunchuk error fetching balance for user %s", user.id)
        response.say(
            "Something went wrong checking your balance. ... Please try again.",
            voice="Polly.Matthew",
        )
    except Exception:
        logger.exception("Unexpected error fetching balance for user %s", user.id)
        response.say("Something went wrong. ... Please try again.", voice="Polly.Matthew")

    response.redirect("/voice/main-menu")
    return twiml_response(response)
