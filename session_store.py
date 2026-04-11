"""
In-memory call session store keyed by Twilio CallSid.
Fine for a single-process hackathon deployment.
"""
from datetime import datetime

_sessions: dict[str, dict] = {}


def set_session(call_sid: str, data: dict) -> None:
    _sessions[call_sid] = {**data, "updated_at": datetime.utcnow()}


def get_session(call_sid: str) -> dict | None:
    return _sessions.get(call_sid)


def update_session(call_sid: str, data: dict) -> None:
    existing = _sessions.get(call_sid, {})
    existing.update(data)
    existing["updated_at"] = datetime.utcnow()
    _sessions[call_sid] = existing


def clear_session(call_sid: str) -> None:
    _sessions.pop(call_sid, None)
