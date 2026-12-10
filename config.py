import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# Default Credentials & Settings
VCLASS_BASE_URL = os.getenv("VCLASS_BASE_URL", "https://v-class.gunadarma.ac.id")
VCLASS_USERNAME = os.getenv("VCLASS_USERNAME", "")
VCLASS_PASSWORD = os.getenv("VCLASS_PASSWORD", "")

STUDENT_NAME = os.getenv("STUDENT_NAME", "")
STUDENT_NPM = os.getenv("STUDENT_NPM", "")
STUDENT_CLASS = os.getenv("STUDENT_CLASS", "")

# LLM Provider Configuration (9router / OpenAI Compatible / Direct Gemini / Muse)
# Versi fork ini: LLM_PROVIDER=muse adalah default yang didukung tanpa API key.
# Mode muse: prompt ditulis ke muse_queue/, jawaban dibaca dari muse_answers/
# oleh operator (Muse). Tidak ada LLM eksternal yang dipanggil.
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "muse").lower()
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://9router.com/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", os.getenv("GEMINI_API_KEY", ""))
LLM_MODEL = os.getenv("LLM_MODEL", "ag/gemini-2.5-flash")
USE_MUSE_LLM = LLM_PROVIDER == "muse"

# Fallback LLM Provider Configuration (Generic OpenAI-compatible / any API user owns)
FALLBACK_LLM_PROVIDER = os.getenv("FALLBACK_LLM_PROVIDER", "Fallback").strip()
FALLBACK_LLM_BASE_URL = os.getenv("FALLBACK_LLM_BASE_URL", "").strip()
FALLBACK_LLM_API_KEY = os.getenv("FALLBACK_LLM_API_KEY", "").strip()
FALLBACK_LLM_MODEL = os.getenv("FALLBACK_LLM_MODEL", "").strip()

# Telegram Bot
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_ALLOWED_USER_ID = os.getenv("TELEGRAM_ALLOWED_USER_ID", "")

# Directory paths
OUTPUT_DIR = BASE_DIR / "outputs"
TEMP_DIR = BASE_DIR / "temp"
# Antrean prompt dan jawaban mode Muse (lihat handler/muse_llm.py).
# Kedua direktori ini diabaikan .gitignore; isinya tidak pernah di-commit.
MUSE_QUEUE_DIR = BASE_DIR / "muse_queue"
MUSE_ANSWER_DIR = BASE_DIR / "muse_answers"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
TEMP_DIR.mkdir(parents=True, exist_ok=True)
MUSE_QUEUE_DIR.mkdir(parents=True, exist_ok=True)
MUSE_ANSWER_DIR.mkdir(parents=True, exist_ok=True)
