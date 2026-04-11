from fastapi.responses import Response


def twiml_response(twiml) -> Response:
    """Wrap a Twilio VoiceResponse as a FastAPI Response with the correct XML content-type."""
    return Response(content=str(twiml), media_type="application/xml")
