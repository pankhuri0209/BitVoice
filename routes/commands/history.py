"""Handle the "transaction history" voice intent."""

import logging

from fastapi.responses import Response
from twilio.twiml.voice_response import VoiceResponse

from services.nunchuk import NunchukError, NunchukService
from utils import twiml_response

logger = logging.getLogger(__name__)


async def handle_history(user) -> Response:
    """Read back the last 5 transactions with direction, amount in sats and USD."""
    response = VoiceResponse()
    try:
        nunchuk = NunchukService(user.nunchuk_wallet_id, user.agent_key_xfp)
        txns = await nunchuk.list_transactions(limit=5)

        if not txns:
            response.say("You have no recent transactions.", voice="Polly.Matthew")
        else:
            response.say(f"Your last {len(txns)} transactions.", voice="Polly.Matthew")
            for i, tx in enumerate(txns, 1):
                raw_amount = tx.get("amount", tx.get("value", 0))
                abs_sats = abs(int(raw_amount)) if raw_amount else 0

                try:
                    usd = await nunchuk.convert_currency(abs_sats, "sat", "USD")
                    usd_str = f"about {usd:.2f} dollars"
                except Exception:
                    usd_str = "unknown dollar value"

                direction = "received" if int(raw_amount or 0) > 0 else "sent"
                response.say(
                    f"Transaction {i}. ... "
                    f"{direction} {abs_sats:,} satoshis, {usd_str}.",
                    voice="Polly.Matthew",
                )

    except NunchukError:
        logger.exception("Nunchuk error fetching history for user %s", user.id)
        response.say(
            "Something went wrong loading your history. ... Please try again.",
            voice="Polly.Matthew",
        )
    except Exception:
        logger.exception("Unexpected error in history handler for user %s", user.id)
        response.say("Something went wrong. ... Please try again.", voice="Polly.Matthew")

    response.redirect("/voice/main-menu")
    return twiml_response(response)
