from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_phone_number: str = ""
    openai_api_key: str = ""
    nunchuk_agent_xfp: str = ""
    database_url: str = "sqlite+aiosqlite:///./bitvoice.db"
    secret_key: str = "change-me-to-random-string"
    base_url: str = "http://localhost:8000"
    skip_twilio_validation: bool = False

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
