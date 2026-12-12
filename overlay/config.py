import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV_PATH = ROOT / ".env"
DATA_DIR = ROOT / "data"
NOTES_PATH = DATA_DIR / "dossiers.json"
WINDOW_PATH = DATA_DIR / "window.json"
COMPANIES_PATH = ROOT / "companies.csv"
DEFAULT_MODEL = "gpt-6-luna"


def load_env(path=ENV_PATH):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Config:
    api_key: str
    base_url: str
    model: str
    detail: str


def load_config():
    load_env()
    detail = os.environ.get("OVERLAY_DETAIL", "high").strip().lower() or "high"
    if detail not in {"low", "high", "auto"}:
        detail = "high"
    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/")
    return Config(
        api_key=os.environ.get("OPENAI_API_KEY", "").strip(),
        base_url=base or "https://api.openai.com/v1",
        model=os.environ.get("OVERLAY_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL,
        detail=detail,
    )
