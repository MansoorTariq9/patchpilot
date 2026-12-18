import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")


def _clean_env(name: str, default: str = "") -> str:
    val = os.getenv(name, default).strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
        val = val[1:-1].strip()
    return val


@dataclass(frozen=True)
class Settings:
    openai_api_key: str = _clean_env("OPENAI_API_KEY")
    patch_model: str = _clean_env("PATCH_MODEL", "gpt-5.4-mini")
    max_retries: int = 3
    test_timeout_sec: int = 8
    base_dir: Path = BASE_DIR
    static_dir: Path = BASE_DIR / "static"


settings = Settings()
