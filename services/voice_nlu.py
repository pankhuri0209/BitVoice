"""
Voice NLU service:
  - transcribe_audio()  → Whisper speech-to-text
  - parse_intent()      → GPT-4o-mini intent extraction
  - clean_email()       → GPT-4o-mini spoken-email normalisation
"""

import io
import json
import logging

import httpx
from openai import AsyncOpenAI

from config import settings

logger = logging.getLogger(__name__)

_client = AsyncOpenAI(api_key=settings.openai_api_key)

_INTENT_SYSTEM_PROMPT = """\
You are a voice command parser for BitVoice, a Bitcoin wallet.
Parse the user's spoken command into a structured operation.

Return ONLY valid JSON, no markdown, no explanation:
{
  "intent": "balance" | "send" | "receive" | "history" | "help" | "unknown",
  "amount": <number or null>,
  "currency": "USD" | "INR" | "BTC" | "sats" | null,
  "recipient": "<name or phone number or null>"
}

Interpretation rules:
- "How much do I have" / "what's my balance" / "check balance" → balance
- "Send X dollars to Y" / "pay Y X bucks" / "transfer X to Y" → send
- "I want to receive" / "get my address" / "deposit" → receive
- "Show my transactions" / "what did I spend" / "history" → history
- Be generous in interpretation. Colloquial speech is expected.\
"""


async def transcribe_audio(recording_url: str) -> str:
    """
    Download a Twilio recording and transcribe it with OpenAI Whisper.

    Twilio recording URLs require Basic Auth with the account SID/token.
    We request the .wav variant which is always available.
    """
    async with httpx.AsyncClient(timeout=30.0) as http:
        resp = await http.get(
            recording_url,
            auth=(settings.twilio_account_sid, settings.twilio_auth_token),
            follow_redirects=True,
        )
        resp.raise_for_status()
        audio_bytes = resp.content

    audio_file = io.BytesIO(audio_bytes)
    audio_file.name = "audio.wav"

    transcript = await _client.audio.transcriptions.create(
        model="whisper-1",
        file=audio_file,
    )
    logger.debug("Whisper transcript: %r", transcript.text)
    return transcript.text


async def parse_intent(transcript: str) -> dict:
    """
    Send a transcript to GPT-4o-mini and extract a structured intent dict.

    Returns a dict with keys: intent, amount, currency, recipient.
    Falls back to {"intent": "unknown"} on any parse error.
    """
    response = await _client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": _INTENT_SYSTEM_PROMPT},
            {"role": "user", "content": transcript},
        ],
        response_format={"type": "json_object"},
        temperature=0,
        max_tokens=150,
    )

    raw = response.choices[0].message.content or "{}"
    # Strip accidental ```json fences
    raw = raw.strip().lstrip("```json").lstrip("```").rstrip("```").strip()

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("GPT returned non-JSON: %r", raw)
        return {"intent": "unknown"}

    return {
        "intent": parsed.get("intent", "unknown"),
        "amount": parsed.get("amount"),
        "currency": parsed.get("currency"),
        "recipient": parsed.get("recipient"),
    }


async def clean_email(spoken_email: str) -> str:
    """
    Use GPT-4o-mini to normalise a spoken email address into a proper email string.

    Examples:
        "john at gmail dot com"                       → "john@gmail.com"
        "sarah underscore smith at yahoo dot co dot uk" → "sarah_smith@yahoo.co.uk"
    """
    response = await _client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {
                "role": "system",
                "content": (
                    "Convert the spoken email address to a proper email format. "
                    "Return ONLY the email address, nothing else — no explanation, no punctuation.\n"
                    "Examples:\n"
                    "  'john at gmail dot com' → john@gmail.com\n"
                    "  'alice one two three at proton mail dot com' → alice123@protonmail.com"
                ),
            },
            {"role": "user", "content": spoken_email},
        ],
        temperature=0,
        max_tokens=60,
    )
    email = response.choices[0].message.content.strip().lower()
    logger.info("Cleaned email: %r → %r", spoken_email, email)
    return email
