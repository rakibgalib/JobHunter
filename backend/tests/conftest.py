import pytest


@pytest.fixture(autouse=True)
def no_real_credentials(monkeypatch):
    """Tests must never message Telegram or bill an API, whatever is in the shell or .env."""
    for name in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN",
                 "GEMINI_API_KEY", "PORTAL_AI_MODEL"):
        monkeypatch.delenv(name, raising=False)
