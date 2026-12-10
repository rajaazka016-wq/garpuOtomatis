"""Mode Muse tanpa LLM eksternal.

Alur: pemanggil menulis prompt ke muse_queue/<id>.json, lalu operator
(Muse) membaca antrean itu dan menulis jawaban ke muse_answers/<id>.json.
Tidak ada API key, tidak ada panggilan HTTP ke LLM mana pun, dan modul ini
TIDAK PERNAH mengarang jawaban: kalau jawaban belum ada, ask() melempar
MuseAnswerPending dengan queue_id supaya pemanggil tahu harus menunggu.

Dipakai saat config.LLM_PROVIDER == "muse".
"""

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

import config


class MuseAnswerPending(Exception):
    """Jawaban Muse untuk sebuah prompt antrean belum tersedia."""

    def __init__(self, queue_id: str, message: str = ""):
        super().__init__(message or f"Jawaban Muse belum tersedia (queue_id: {queue_id})")
        self.queue_id = queue_id


def _queue_path(queue_id: str) -> Path:
    return config.MUSE_QUEUE_DIR / f"{queue_id}.json"


def _answer_path(queue_id: str) -> Path:
    return config.MUSE_ANSWER_DIR / f"{queue_id}.json"


def read_answer(queue_id: str) -> Optional[str]:
    """Baca jawaban Muse untuk queue_id, atau None kalau belum ada."""
    path = _answer_path(queue_id)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    answer = data.get("answer") if isinstance(data, dict) else None
    if isinstance(answer, str) and answer.strip():
        return answer
    return None


def list_pending() -> List[str]:
    """Daftar queue_id yang promptnya sudah ditulis tapi jawabannya belum ada."""
    pending = []
    for path in sorted(config.MUSE_QUEUE_DIR.glob("*.json")):
        queue_id = path.stem
        if read_answer(queue_id) is None:
            pending.append(queue_id)
    return pending


class MuseLLMClient:
    """Klien LLM mode Muse berbasis file antrean (tanpa API key)."""

    def __init__(self, queue_dir: Optional[Path] = None, answer_dir: Optional[Path] = None):
        self.queue_dir = Path(queue_dir) if queue_dir else config.MUSE_QUEUE_DIR
        self.answer_dir = Path(answer_dir) if answer_dir else config.MUSE_ANSWER_DIR
        self.queue_dir.mkdir(parents=True, exist_ok=True)
        self.answer_dir.mkdir(parents=True, exist_ok=True)

    def ask(self, prompt: str, context: str = "", timeout_seconds: float = 2.0) -> str:
        """Tulis prompt ke antrean, lalu tunggu jawaban singkat.

        Kalau dalam timeout_seconds belum ada jawaban di muse_answers/,
        lempar MuseAnswerPending (dengan queue_id) dan JANGAN mengarang
        jawaban apa pun.
        """
        queue_id = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S") + uuid.uuid4().hex[:8]
        payload = {
            "queue_id": queue_id,
            "prompt": prompt,
            "context": context or "",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        (self.queue_dir / f"{queue_id}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        deadline = time.monotonic() + max(0.0, timeout_seconds)
        while True:
            answer = None
            path = self.answer_dir / f"{queue_id}.json"
            if path.exists():
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    if isinstance(data, dict) and isinstance(data.get("answer"), str) and data["answer"].strip():
                        answer = data["answer"]
                except Exception:
                    answer = None
            if answer is not None:
                return answer
            if time.monotonic() >= deadline:
                raise MuseAnswerPending(queue_id)
            time.sleep(0.5)
