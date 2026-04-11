from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_phone_number: str = ""
    openai_api_key: str = ""
    nunchuk_agent_xfp: str = ""
    database_url: str = "sqlite+aiosqlite:///./bitvoice.db"
    secret_key: str = "change-me-to-random-string"

    # Must be the public HTTPS URL that Twilio posts webhooks to.
    # In production this is your Railway / Render / Fly domain.
    # In local dev this is your ngrok tunnel URL.
    base_url: str = "http://localhost:8000"

    # Disable Twilio signature validation in local dev only.
    # Always False (default) in production.
    skip_twilio_validation: bool = False

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
