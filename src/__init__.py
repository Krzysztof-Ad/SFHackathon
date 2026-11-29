"""Offline research branch ('tomek'): API key access and live trading are disabled."""

from sf_hackathon_client import GameClient

BASE_URL = ""
OFFLINE_ONLY_ERROR = (
    "Live API access and API keys are intentionally disabled on branch 'tomek'. "
    "Use offline backtesting / local replay datasets only."
)


def connect(*, timeout: float = 10.0, max_retries: int = 2) -> GameClient:
    """Refuse to open any live GameClient connection on the offline 'tomek' branch."""
    raise RuntimeError(OFFLINE_ONLY_ERROR)
