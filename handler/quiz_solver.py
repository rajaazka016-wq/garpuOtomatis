"""
V-Class Autonomous Quiz Solver Engine (Enhanced Version)
--------------------------------------------------------
Fitur Utama:
1. Section-Based RAG Otomatis:
   - Mengunduh materi perkuliahan (.pptx / .pdf / .page / transkrip video) dari section yang sama secara dinamis.
   - Ekstrak teks langsung ke memori (ephemeral storage), dibersihkan otomatis pasca submit.
2. Self-Consistency Multi-Pass (Anti-Halu Pra-Submit):
   - Kuis durasi > 15 menit (Kuis Teori 60m): 3-pass voting independen dengan temperature 0.2.
   - Kuis durasi <= 15 menit (Pre/Post-Test Praktikum 10m): otomatis fast-inference single pass (temperature 0.1).
3. Dynamic Deadline Budgeting:
   - Membaca batas waktu kuis secara dinamis (10m vs 60m).
   - Target submit: minimal 1 menit sebelum cutoff (menit ke-9 untuk tes 10m, menit ke-55 untuk kuis 60m).
   - Emergency Flush: Jika sisa waktu kuis < 60 detik, otomatis simpan semua jawaban dan trigger final submit seketika!
4. Failover Provider Cadangan (Generic Fallback):
   - Primary: 9Router (ag/gemini-3.8-flash-high).
   - Fallback: Generic OpenAI-compatible (.env: Groq / OpenRouter / OpenAI / dll).
   - Auto failover jika primary terkena 429 / 500 / timeout.
5. Laporan Terpadu:
   - JSON report & TXT report di outputs/.
   - Terintegrasi langsung dengan laporan konsolidasi harian (outputs/laporan_pengerjaan_YYYY-MM-DD.txt).
"""

import os
import re
import sys
import json
import time
import shutil
import logging
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Callable
from urllib.parse import urljoin, urlparse, parse_qs
from bs4 import BeautifulSoup
from openai import OpenAI

import config
from moodle import MoodleClient
from laporan_consolidator import append_task_report

# Logging configuration
logger = logging.getLogger("quiz_solver")
logger.setLevel(logging.INFO)
logger.propagate = False

formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
LOG_FILE = config.BASE_DIR / "run_log.txt"

# Add file handler if not present
if not any(isinstance(h, logging.FileHandler) for h in logger.handlers):
    fh = logging.FileHandler(str(LOG_FILE), encoding="utf-8", mode="a")
    fh.setFormatter(formatter)
    logger.addHandler(fh)

# Add stream handler if not present
if not any(isinstance(h, logging.StreamHandler) for h in logger.handlers):
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(formatter)
    logger.addHandler(ch)


def extract_pptx_text(pptx_path: Path) -> str:
    """Ekstrak seluruh teks dari file presentasi PPTX via XML internal."""
    text_runs = []
    try:
        with zipfile.ZipFile(pptx_path, "r") as z:
            slide_files = sorted(
                [f for f in z.namelist() if f.startswith("ppt/slides/slide") and f.endswith(".xml")]
            )
            for sfile in slide_files:
                xml_content = z.read(sfile)
                tree = ET.fromstring(xml_content)
                for node in tree.iter():
                    if node.tag.endswith("}t") and node.text:
                        text_runs.append(node.text)
    except Exception as e:
        logger.warning(f"Gagal ekstrak PPTX {pptx_path.name}: {e}")
    return " ".join(text_runs)


def extract_pdf_text(pdf_path: Path) -> str:
    """Ekstrak seluruh teks dari file PDF materi kuliah."""
    text_parts = []
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(pdf_path))
        for idx, page in enumerate(reader.pages):
            txt = page.extract_text()
            if txt:
                text_parts.append(txt)
    except Exception as e:
        logger.warning(f"Gagal ekstrak PDF {pdf_path.name}: {e}")
    return "\n".join(text_parts)


def extract_youtube_transcript(url: str) -> str:
    """
    Ekstrak transkrip subtitle YouTube jika materi berbentuk video.

    PITFALL: `youtube_transcript_api` versi baru mengembalikan
    FetchedTranscriptSnippet sebagai dataclass, bukan dict. Kode lama memakai
    snippet["text"] sehingga selalu TypeError lalu ditelan except -> transkrip
    SELALU kosong (materi video tidak pernah masuk RAG).
    """
    try:
        from youtube_transcript_api import YouTubeTranscriptApi

        m = re.search(r"(?:v=|youtu\.be/|embed/)([A-Za-z0-9_-]{11})", url)
        if not m:
            return ""
        video_id = m.group(1)

        api = YouTubeTranscriptApi()
        transcript = api.fetch(video_id, languages=["id", "en"])

        parts = []
        for s in transcript:
            # dukung dataclass (baru) dan dict (lama)
            text = getattr(s, "text", None)
            if text is None and isinstance(s, dict):
                text = s.get("text")
            if text:
                parts.append(text)

        full = " ".join(parts).strip()
        if not full:
            logger.warning(f"Transkrip YouTube {video_id} kosong setelah parsing.")
        return full
    except Exception as e:
        logger.warning(f"Tidak dapat mengambil subtitle YouTube ({url}): {type(e).__name__}: {e}")
        return ""


def extract_ipynb_text(ipynb_path: Path) -> str:
    """
    Ekstrak teks dari Jupyter notebook (.ipynb) sebagai materi kuliah.

    Materi praktikum Gunadarma sering berbentuk notebook, bukan slide. Tanpa
    extractor ini, RAG untuk pertemuan tersebut kosong total.
    """
    import json as _json

    try:
        nb = _json.loads(ipynb_path.read_text(encoding="utf-8", errors="ignore"))
    except Exception as e:
        logger.warning(f"Gagal parse ipynb {ipynb_path.name}: {e}")
        return ""

    parts = []
    for cell in nb.get("cells", []):
        ctype = cell.get("cell_type")
        src = cell.get("source", "")
        if isinstance(src, list):
            src = "".join(src)
        src = src.strip()
        if not src:
            continue
        if ctype == "markdown":
            parts.append(src)
        elif ctype == "code":
            parts.append(f"[kode]\n{src}")
    return "\n\n".join(parts)


class SectionRAGLoader:
    """Pengelola unduhan dan ekstraksi materi perkuliahan satu section secara dinamis (Ephemeral)."""

    def __init__(self, client: MoodleClient, quiz_id: str, section_resources: Optional[List[Dict]] = None):
        self.client = client
        self.quiz_id = str(quiz_id)
        self.temp_dir = config.TEMP_DIR / f"quiz_{quiz_id}_materi"
        self.section_resources = section_resources or []
        self.course_title = "Mata Kuliah"
        self.section_title = "Section Perkuliahan"

    def locate_section_resources_if_empty(self):
        """Cari quiz_id di semua enrolled courses untuk menemukan sibling materials."""
        if self.section_resources:
            return

        logger.info(f"Mencari sibling materials untuk Kuis ID {self.quiz_id} di seluruh kursus...")
        try:
            courses = self.client.get_enrolled_courses()
            for c in courses:
                acts = self.client.scan_course_activities(c["id"])
                for a in acts:
                    if str(a.get("quiz_id")) == self.quiz_id:
                        self.section_resources = a.get("section_resources", [])
                        self.course_title = c.get("title", "Mata Kuliah")
                        self.section_title = a.get("section_title", "Section Perkuliahan")
                        logger.info(
                            f"Kuis ditemukan di [{self.course_title}] -> Section: [{self.section_title}]. "
                            f"Total materials: {len(self.section_resources)}"
                        )
                        return
        except Exception as e:
            logger.warning(f"Pencarian otomatis section materials gagal: {e}")

    def load_context(self) -> str:
        """
        Download materi dan ekstrak teks ke string konteks RAG.

        PENTING: konteks WAJIB hanya dari section_resources milik kuis ini.
        Dulu fungsi ini ikut menyedot semua `*.pptx` di temp/ dan transkrip M03
        yang di-hardcode, sehingga kuis M04 bisa dijawab dengan slide M02.
        Kontaminasi itu tidak terdeteksi quality gate mana pun.
        """
        self.locate_section_resources_if_empty()

        context_blocks = []

        if not self.section_resources:
            logger.warning(
                "Tidak ada section_resources untuk kuis ini. "
                "Konteks RAG kosong — jawaban akan murni dari penalaran model. "
                "Kualitas lebih rendah, jangan diam-diam dianggap normal."
            )
            return ""

        self.temp_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"Mengunduh {len(self.section_resources)} materi kuliah online dari section...")

        for res in self.section_resources:
            title = res.get("title", "Materi")
            url = res.get("url", "")
            res_type = res.get("type", "resource")

            if not url:
                continue

            clean_name = "".join(c for c in title if c.isalnum() or c in (" ", "_", "-")).strip()

            try:
                if res_type == "url":
                    # PENTING: `url` di sini adalah halaman modul Moodle
                    # (/mod/url/view.php?id=NNN), BUKAN URL target. Harus
                    # di-resolve dulu lewat redirect, kalau tidak regex
                    # YouTube tidak pernah match dan transkrip selalu kosong.
                    target_url = url
                    try:
                        r_url = self.client.session.get(url, allow_redirects=True, timeout=20)
                        if r_url.url and "v-class.gunadarma.ac.id/mod/url" not in r_url.url:
                            target_url = r_url.url
                    except Exception as e_res:
                        logger.warning(f"Gagal resolve URL modul '{title}': {e_res}")

                    yt_text = extract_youtube_transcript(target_url)
                    if yt_text:
                        context_blocks.append(f"=== MATERI VIDEO ({title}) ===\n{yt_text[:15000]}")
                        logger.info(f"Transkrip video terekstrak: {title} ({len(yt_text)} char)")
                    else:
                        logger.info(f"URL bukan video / tanpa transkrip: {title} -> {target_url[:80]}")
                    continue

                if res_type == "page":
                    r_page = self.client.session.get(url)
                    soup_page = BeautifulSoup(r_page.text, "html.parser")
                    main_div = soup_page.find("div", role="main") or soup_page.find("div", id="intro")
                    if main_div:
                        page_text = main_div.get_text(separator=" ", strip=True)
                        if page_text:
                            context_blocks.append(f"=== MATERI HALAMAN ({title}) ===\n{page_text[:12000]}")
                            logger.info(f"Berhasil ekstrak teks halaman: {title}")
                    continue

                # Stream download resource (.pptx / .pdf)
                resp = self.client.session.get(url, stream=True, timeout=30)
                if resp.status_code != 200:
                    continue

                content_disp = resp.headers.get("Content-Disposition", "")
                m_fname = re.search(r'filename=["\']?([^"\';]+)["\']?', content_disp)
                if m_fname:
                    ext = Path(m_fname.group(1)).suffix.lower()
                else:
                    ext = Path(urlparse(resp.url).path).suffix.lower()

                if not ext:
                    ext = ".pptx" if "presentation" in resp.headers.get("Content-Type", "") else ".pdf"

                local_file = self.temp_dir / f"{clean_name}{ext}"
                with open(local_file, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=16384):
                        f.write(chunk)

                # Ekstrak teks sesuai ekstensi
                if ext in [".pptx", ".ppt"]:
                    extracted = extract_pptx_text(local_file)
                elif ext in [".pdf"]:
                    extracted = extract_pdf_text(local_file)
                elif ext in [".ipynb"]:
                    extracted = extract_ipynb_text(local_file)
                elif ext in [".docx"]:
                    try:
                        import docx  # python-docx
                        d = docx.Document(str(local_file))
                        extracted = "\n".join(p.text for p in d.paragraphs if p.text.strip())
                    except Exception as e_docx:
                        logger.warning(f"Gagal ekstrak docx {local_file.name}: {e_docx}")
                        extracted = ""
                elif ext in [".txt", ".md", ".csv"]:
                    extracted = local_file.read_text(encoding="utf-8", errors="ignore")
                else:
                    extracted = ""

                if extracted:
                    logger.info(f"Materi terunduh & terekstrak: {local_file.name} ({len(extracted)} karakter)")
                    context_blocks.append(f"=== MATERI KULIAH ({title}) ===\n{extracted}")
                else:
                    logger.warning(
                        f"Materi terunduh tetapi nihil teks: {local_file.name} (ext={ext}). "
                        f"RAG kehilangan satu sumber — jangan dianggap normal."
                    )

            except Exception as ex:
                logger.warning(f"Gagal memproses materi '{title}': {ex}")

        full_context = "\n\n".join(context_blocks)
        logger.info(f"Total konteks materi RAG terkumpul: {len(full_context)} karakter.")
        return full_context

    def cleanup(self):
        """Hapus direktori temporary unduhan materi."""
        if self.temp_dir.exists():
            shutil.rmtree(self.temp_dir, ignore_errors=True)
            logger.info("Temporary lecture materials cleaned up.")


class DeadlineBudgeter:
    """Manajer alokasi waktu pengerjaan kuis & pengaman Emergency Flush."""

    def __init__(self, time_limit_minutes: int = 60):
        self.time_limit_minutes = max(1, time_limit_minutes)
        self.start_timestamp = time.time()

        # Konfigurasi mode kilat vs mode normal
        self.is_fast_mode = (self.time_limit_minutes <= 15)

        # Buffer target finish (1 menit sebelum cutoff untuk kuis 10m, 5 menit untuk kuis 60m)
        if self.time_limit_minutes <= 10:
            self.target_buffer_seconds = 60.0
        elif self.time_limit_minutes <= 15:
            self.target_buffer_seconds = 90.0
        else:
            self.target_buffer_seconds = 300.0

        self.hard_cutoff_timestamp = self.start_timestamp + (self.time_limit_minutes * 60)
        self.target_finish_timestamp = self.hard_cutoff_timestamp - self.target_buffer_seconds

    def get_remaining_seconds(self) -> float:
        """Sisa waktu aktual sebelum batas waktu kuis habis di server Moodle."""
        return max(0.0, self.hard_cutoff_timestamp - time.time())

    def get_target_remaining_seconds(self) -> float:
        """Sisa waktu sebelum target finish tercapai."""
        return max(0.0, self.target_finish_timestamp - time.time())

    def is_emergency(self) -> bool:
        """True jika sisa waktu kuis tinggal kurang dari 60 detik."""
        return self.get_remaining_seconds() < 60.0

    def get_question_budget(self, remaining_questions: int) -> float:
        """Hitung jatah waktu per soal secara dinamis."""
        rem_sec = self.get_target_remaining_seconds()
        rem_q = max(1, remaining_questions)
        return max(4.0, rem_sec / rem_q)


class LLMChoiceEngine:
    """Mesin pemilih jawaban dengan fitur Failover Provider dan Self-Consistency Multi-Pass."""

    def __init__(self, progress_callback: Optional[Callable[[str], None]] = None):
        # Mode Muse: tanpa API key, tanpa OpenAI client. Jawaban datang dari
        # Muse lewat antrean file (handler/muse_llm.py). Jangan buat OpenAI
        # client di sini supaya init tidak crash saat API key kosong.
        self.is_muse = getattr(config, "LLM_PROVIDER", "") == "muse"
        self.muse_client = None
        if self.is_muse:
            from handler.muse_llm import MuseLLMClient

            self.muse_client = MuseLLMClient()
            self.primary_client = None
            self.primary_model = "muse"
        else:
            self.primary_client = OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY)
            self.primary_model = config.LLM_MODEL
        self.progress_callback = progress_callback
        self.current_q_num = ""

        self.has_fallback = bool(
            config.FALLBACK_LLM_API_KEY and config.FALLBACK_LLM_BASE_URL and config.FALLBACK_LLM_MODEL
        ) and not self.is_muse
        if self.has_fallback:
            self.fallback_client = OpenAI(
                base_url=config.FALLBACK_LLM_BASE_URL, api_key=config.FALLBACK_LLM_API_KEY
            )
            self.fallback_model = config.FALLBACK_LLM_MODEL
        else:
            self.fallback_client = None
            self.fallback_model = None

    def health_check(self) -> Optional[str]:
        """Cek ketersediaan provider LLM SEBELUM attempt kuis dimulai.

        Return nama provider yang hidup, atau None kalau primary DAN fallback
        sama-sama tidak bisa dihubungi. Dipakai solve_entire_quiz untuk abort
        pra-attempt: lebih baik kuis tidak dikerjakan daripada attempt terbuang
        diisi jawaban kosong/placeholder (kasus quiz 16300, 7 Nov 2026).
        Mode Muse: tidak ada panggilan live yang bisa dicek; antrean file
        selalu siap ditulis, jadi kembalikan "muse" (jawaban menyusul dari
        operator Muse, bukan dari LLM eksternal).
        """
        if self.is_muse:
            return "muse"
        try:
            self.primary_client.chat.completions.create(
                model=self.primary_model,
                messages=[{"role": "user", "content": "reply OK"}],
                max_tokens=5,
                timeout=15.0,
            )
            return f"primary:{self.primary_model}"
        except Exception as e_prim:
            logger.warning(f"[HealthCheck] Primary gagal: {type(e_prim).__name__}: {e_prim}")

        if self.has_fallback and self.fallback_client:
            try:
                self.fallback_client.chat.completions.create(
                    model=self.fallback_model,
                    messages=[{"role": "user", "content": "reply OK"}],
                    max_tokens=5,
                    timeout=15.0,
                )
                return f"fallback:{self.fallback_model}"
            except Exception as e_fb:
                logger.warning(f"[HealthCheck] Fallback gagal: {type(e_fb).__name__}: {e_fb}")

        return None

    def _call_llm_single(self, prompt: str, temperature: float = 0.1) -> Tuple[Optional[str], Optional[str], str]:
        """Panggil satu inferensi LLM dengan auto-reconnect (timeout 35s, maks 3 attempt) sebelum failover ke fallback."""
        # Mode Muse: prompt masuk antrean, jawaban JSON dibaca dari muse_answers/.
        # Kalau jawaban belum ada, kembalikan None agar pemanggil memakai jalur
        # gagal yang sudah ada (jangan mengarang jawaban pilihan ganda).
        if self.is_muse:
            from handler.muse_llm import MuseAnswerPending

            try:
                raw = self.muse_client.ask(prompt)
            except MuseAnswerPending as e:
                logger.warning(f"[Muse] Jawaban belum tersedia (queue_id: {e.queue_id})")
                self.last_muse_queue_id = e.queue_id
                return None, None, f"Jawaban Muse belum tersedia (queue_id: {e.queue_id})"
            try:
                raw = re.sub(r"^```json\s*", "", raw.strip())
                raw = re.sub(r"^```\s*", "", raw)
                raw = re.sub(r"\s*```$", "", raw)
                data = json.loads(raw)
                return str(data.get("selected_value")), str(data.get("selected_letter")), str(data.get("reasoning"))
            except Exception as e:
                logger.warning(f"[Muse] Jawaban bukan JSON yang valid: {e}")
                return None, None, f"Jawaban Muse bukan JSON yang valid: {e}"

        max_primary_attempts = 3
        last_prim_err = None

        # 1. Coba Primary Client (3x attempt / 2x reconnect)
        for attempt in range(1, max_primary_attempts + 1):
            try:
                if attempt > 1:
                    wait_sec = 2 * (attempt - 1)
                    logger.warning(
                        f"[Primary 9router] Reconnecting attempt {attempt}/{max_primary_attempts} "
                        f"(jeda {wait_sec}s karena error: {last_prim_err})..."
                    )
                    if self.progress_callback:
                        q_info = f"soal #{self.current_q_num}" if self.current_q_num else "soal"
                        self.progress_callback(f"Koneksi timeout, mencoba menyambung ulang ({attempt}/{max_primary_attempts})...", "reconnecting")
                    time.sleep(wait_sec)
                    # Re-instantiate client untuk mereset socket keep-alive yang mungkin macet
                    self.primary_client = OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY)

                resp = self.primary_client.chat.completions.create(
                    model=self.primary_model,
                    messages=[
                        {"role": "system", "content": "You are a precise academic exam solver. Return JSON only."},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=temperature,
                    timeout=35.0,
                )
                raw = resp.choices[0].message.content.strip()
                raw = re.sub(r"^```json\s*", "", raw)
                raw = re.sub(r"^```\s*", "", raw)
                raw = re.sub(r"\s*```$", "", raw)
                data = json.loads(raw)
                return str(data.get("selected_value")), str(data.get("selected_letter")), str(data.get("reasoning"))
            except Exception as e_prim:
                last_prim_err = e_prim
                logger.warning(
                    f"Primary LLM ({self.primary_model}) attempt {attempt}/{max_primary_attempts} gagal: {type(e_prim).__name__}: {e_prim}"
                )

        # 2. Coba Fallback Client jika tersedia setelah Primary 3x gagal
        if self.has_fallback and self.fallback_client:
            logger.info(
                f"Primary gagal setelah 3x attempt. Mengaktifkan Fallback Provider: {config.FALLBACK_LLM_PROVIDER} ({self.fallback_model})..."
            )
            for fb_attempt in range(1, 3):
                try:
                    if fb_attempt > 1:
                        time.sleep(2)
                        self.fallback_client = OpenAI(
                            base_url=config.FALLBACK_LLM_BASE_URL, api_key=config.FALLBACK_LLM_API_KEY
                        )
                    resp_fb = self.fallback_client.chat.completions.create(
                        model=self.fallback_model,
                        messages=[
                            {"role": "system", "content": "You are a precise academic exam solver. Return JSON only."},
                            {"role": "user", "content": prompt},
                        ],
                        temperature=temperature,
                        timeout=35.0,
                    )
                    raw_fb = resp_fb.choices[0].message.content.strip()
                    raw_fb = re.sub(r"^```json\s*", "", raw_fb)
                    raw_fb = re.sub(r"^```\s*", "", raw_fb)
                    raw_fb = re.sub(r"\s*```$", "", raw_fb)
                    data_fb = json.loads(raw_fb)
                    return (
                        str(data_fb.get("selected_value")),
                        str(data_fb.get("selected_letter")),
                        f"[Fallback {config.FALLBACK_LLM_PROVIDER}] {data_fb.get('reasoning')}",
                    )
                except Exception as e_fb:
                    logger.error(f"Fallback LLM ({self.fallback_model}) attempt {fb_attempt}/2 gagal: {type(e_fb).__name__}: {e_fb}")

        return None, None, f"Inferensi gagal di semua provider (Primary error: {last_prim_err})"

    def get_best_choice(
        self,
        q_num: str,
        q_text: str,
        options: List[Dict],
        context: str,
        is_fast_mode: bool = False,
    ) -> Tuple[str, str, str, Dict]:
        """
        Pilih jawaban terbaik.
        - Jika fast mode: single pass (temperature 0.1).
        - Jika normal mode: 3-pass self-consistency voting.
        """
        self.current_q_num = str(q_num)
        options_formatted = "\n".join(
            [f"{opt['letter']}. {opt['text']} (Value: {opt['value']})" for opt in options]
        )

        prompt = f"""Anda adalah pakar akademik mata kuliah Komputasi Big Data / Struktur Data (Universitas Gunadarma).
Berikut adalah referensi materi perkuliahan resmi:
----------------------------------------
{context[:25000]}
----------------------------------------

Berikut soal kuis pilihan ganda yang harus dijawab dengan sangat akurat:
Nomor Soal: {q_num}
Pertanyaan:
{q_text}

Pilihan Jawaban:
{options_formatted}

Tugas:
Pilihlah SATU jawaban yang paling tepat sesuai materi kuliah resmi di atas.
Berikan respon HANYA dalam format JSON valid berikut tanpa markdown backticks tambahan:
{{
  "selected_value": "<value dari opsi terpilih>",
  "selected_letter": "<huruf opsi, misal A / B / C / D>",
  "reasoning": "<penjelasan singkat 1 kalimat alasan memilih dan referensi slide>"
}}"""

        # Fast Mode: Single Pass
        if is_fast_mode:
            val, letter, reason = self._call_llm_single(prompt, temperature=0.1)
            if val is not None:
                return val, letter or "A", reason, {"mode": "fast_single_pass", "confidence": "direct"}
            if getattr(self, "is_muse", False):
                # Mode Muse: jawaban belum ada = JANGAN tebak opsi pertama.
                # Lempar pending supaya soal dibiarkan kosong, bukan dijawab asal.
                from handler.muse_llm import MuseAnswerPending
                raise MuseAnswerPending(getattr(self, "last_muse_queue_id", "unknown"))
            if options:
                return str(options[0]["value"]), options[0].get("letter", "A"), "Fallback awal", {"mode": "fast_fallback"}
            return "", "", "Nihil opsi", {"mode": "error"}

        # Normal Mode: 3-Pass Self-Consistency Voting
        logger.info(f"[Soal #{q_num}] Menjalankan Self-Consistency 3-Pass...")
        votes = []
        pass_results = []
        for p_i in range(1, 4):
            val, letter, reason = self._call_llm_single(prompt, temperature=0.2)
            if val is not None:
                votes.append(val)
                pass_results.append((val, letter or "A", reason))

        if not pass_results:
            if getattr(self, "is_muse", False):
                # Mode Muse: jawaban belum ada = JANGAN tebak opsi pertama.
                from handler.muse_llm import MuseAnswerPending
                raise MuseAnswerPending(getattr(self, "last_muse_queue_id", "unknown"))
            if options:
                return str(options[0]["value"]), options[0].get("letter", "A"), "Fallback (semua pass gagal)", {"mode": "fallback_error"}
            return "", "", "Nihil opsi", {"mode": "error"}

        # Hitung voting suara terbanyak
        from collections import Counter
        counts = Counter(votes)
        winner_val, winner_count = counts.most_common(1)[0]

        # Ambil pasangan letter dan reasoning untuk opsi pemenang
        winner_letter = "A"
        winner_reason = ""
        for val, letter, reason in pass_results:
            if val == winner_val:
                winner_letter = letter
                winner_reason = reason
                break

        confidence = "unanimous (3/3)" if winner_count == 3 else ("majority (2/3)" if winner_count == 2 else "split (1/3)")
        logger.info(f"[Soal #{q_num}] Hasil Voting: Opsi {winner_letter} ({winner_count}/{len(pass_results)} suara - {confidence})")

        meta = {
            "mode": "self_consistency_3pass",
            "votes_count": f"{winner_count}/{len(pass_results)}",
            "confidence": confidence,
        }
        return winner_val, winner_letter, winner_reason, meta


    def solve_match_controls(
        self,
        q_num: str,
        q_text: str,
        controls: List[Dict],
        context: str,
        is_fast_mode: bool = False,
    ) -> Dict[str, str]:
        """
        Selesaikan soal bertipe matching / dropdown table (qtype_match).
        controls: [{'name': 'q123:1_sub0', 'prompt': 'Rata-rata =', 'options': [{'value':'5','text':'22'}, ...]}, ...]
        Return: {'q123:1_sub0': '<value>', ...}
        """
        self.current_q_num = str(q_num)

        controls_desc = []
        for idx, ctrl in enumerate(controls, 1):
            opt_str = " | ".join(f"[{o['value']}] {o['text']}" for o in ctrl["options"])
            controls_desc.append(
                f"Kontrol #{idx}: {ctrl['prompt']}\n  Pilihan: {opt_str}"
            )
        controls_block = "\n".join(controls_desc)

        prompt = f"""Anda adalah pakar akademik mata kuliah terkait (Universitas Gunadarma).
Referensi materi perkuliahan resmi:
-----------------------------------------
{context[:20000]}
-----------------------------------------

Soal #{q_num} bertipe MATCHING / DROPDOWN. Petunjuk soal:
{q_text}

Daftar kontrol yang HARUS diisi:
{controls_block}

Tugas:
Untuk SETIAP kontrol di atas, pilih SATU opsi yang paling tepat dari daftar pilihannya.
Gunakan materi perkuliahan sebagai acuan utama.

Respon HANYA dalam format JSON valid berikut (tanpa markdown backticks):
{{
  "answers": {{
    "<nama_kontrol_persis_seperti_di_daftar>": "<value_opsi_terpilih>"
  }}
}}"""

        def _parse_and_return(raw: str) -> Dict[str, str]:
            if not raw:
                return {}
            cleaned = raw.strip()
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned).strip()
            try:
                data = json.loads(cleaned)
            except Exception:
                m = re.search(r"\{.*\}", cleaned, re.DOTALL)
                if not m:
                    return {}
                try:
                    data = json.loads(m.group(0))
                except Exception:
                    return {}

            ans = data.get("answers", data)
            if not isinstance(ans, dict):
                return {}

            valid_names = {c["name"] for c in controls}
            valid_values = {c["name"]: {o["value"] for o in c["options"]} for c in controls}

            result = {}
            for name, val in ans.items():
                if name in valid_names and str(val) in valid_values[name]:
                    result[name] = str(val)
            return result

        # Mode Muse: jawaban JSON dari antrean; kalau belum ada, kembalikan
        # {} (jangan mengarang pasangan matching).
        if self.is_muse:
            from handler.muse_llm import MuseAnswerPending

            try:
                return _parse_and_return(self.muse_client.ask(prompt))
            except MuseAnswerPending as e:
                logger.warning(f"[Match Solver] Jawaban Muse belum tersedia (queue_id: {e.queue_id})")
                return {}
            except Exception as e:
                logger.warning(f"[Match Solver] Gagal baca jawaban Muse: {e}")
                return {}

        # Primary LLM
        for attempt in range(1, 4):
            try:
                resp = self.primary_client.chat.completions.create(
                    model=self.primary_model,
                    messages=[
                        {"role": "system", "content": "You are a precise matching-question solver. Return JSON only."},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.1,
                    timeout=45.0,
                )
                parsed = _parse_and_return(resp.choices[0].message.content)
                if parsed and len(parsed) == len(controls):
                    return parsed
                if parsed:
                    logger.warning(f"[Match Solver] Parsial: {len(parsed)}/{len(controls)} terisi, retry...")
            except Exception as e:
                logger.warning(f"[Match Solver] Attempt {attempt} gagal: {e}")
                time.sleep(2 * attempt)

        # Fallback
        if self.has_fallback and self.fallback_client:
            try:
                resp_fb = self.fallback_client.chat.completions.create(
                    model=self.fallback_model,
                    messages=[
                        {"role": "system", "content": "You are a precise matching-question solver. Return JSON only."},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.1,
                    timeout=45.0,
                )
                return _parse_and_return(resp_fb.choices[0].message.content)
            except Exception as e_fb:
                logger.error(f"[Match Solver] Fallback gagal: {e_fb}")

        return {}

    def solve_essay_question(self, q_num: str, q_text: str, context: str) -> str:
        """Selesaikan pertanyaan essay menggunakan LLM berdasarkan materi perkuliahan."""
        self.current_q_num = str(q_num)
        prompt = f"""Anda adalah mahasiswa berprestasi dan pakar akademik di Universitas Gunadarma.
Berikut adalah referensi materi perkuliahan resmi:
-----------------------------------------
{context[:25000]}
-----------------------------------------

Berikut adalah soal ujian / kuis bertipe ESSAY / URAIAN yang harus dijawab secara lengkap, ilmiah, dan terstruktur:
Nomor Soal: {q_num}
Pertanyaan:
{q_text}

Tugas:
Tuliskan jawaban esai yang komprehensif, terstruktur, mendalam, dan relevan dengan materi perkuliahan di atas.
Gunakan bahasa Indonesia formal, tata letak poin yang rapi dan jelas.
Berikan HANYA teks jawaban esai langsung tanpa basa-basi pembuka atau penutup."""

        if self.progress_callback:
            self.progress_callback(f"Sedang menyusun jawaban esai #{q_num}...", "dalam proses")

        # Mode Muse: jawaban esai dari antrean; kalau belum ada, kosongkan
        # (jangan kirim placeholder ke dosen).
        if self.is_muse:
            from handler.muse_llm import MuseAnswerPending

            try:
                return self.muse_client.ask(prompt).strip()
            except MuseAnswerPending as e:
                logger.warning(f"[Essay Solver] Jawaban Muse belum tersedia (queue_id: {e.queue_id})")
                return ""

        # Coba Primary LLM Client
        for attempt in range(1, 4):
            try:
                resp = self.primary_client.chat.completions.create(
                    model=self.primary_model,
                    messages=[
                        {"role": "system", "content": "You are a top academic expert writing comprehensive university essay answers."},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.3,
                    timeout=60.0
                )
                ans = resp.choices[0].message.content.strip()
                if ans:
                    return ans
            except Exception as e:
                logger.warning(f"[Essay Solver] Attempt {attempt} failed: {e}")
                time.sleep(2)

        # Fallback Client if available
        if self.has_fallback and self.fallback_client:
            try:
                resp_fb = self.fallback_client.chat.completions.create(
                    model=self.fallback_model,
                    messages=[
                        {"role": "system", "content": "You are a top academic expert writing comprehensive university essay answers."},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.3,
                    timeout=60.0
                )
                return resp_fb.choices[0].message.content.strip()
            except Exception as e_fb:
                logger.error(f"[Essay Solver] Fallback failed: {e_fb}")

        # DILARANG mengirim placeholder: jawaban kosong lebih aman daripada
        # kalimat basa-basi yang terkirim permanen ke dosen (kasus quiz 16300).
        logger.error(f"[Essay Solver] Semua provider gagal untuk soal #{q_num}. Essay dikosongkan.")
        return ""

    def solve_shortanswer_question(self, q_num: str, q_text: str, context: str) -> str:
        """Selesaikan pertanyaan isian singkat / numerik menggunakan LLM."""
        self.current_q_num = str(q_num)
        prompt = f"""Anda adalah mahasiswa berprestasi di Universitas Gunadarma.
Berikut referensi materi perkuliahan:
-----------------------------------------
{context[:20000]}
-----------------------------------------

Pertanyaan Isian Singkat:
{q_text}

Tugas:
Jawab dengan istilah, kata kunci, atau angka yang PERSIS dan SINGKAT (1-3 kata atau angka saja).
Berikan HANYA nilai isian tersebut tanpa penjelasan tambahan."""

        # Mode Muse: jawaban singkat dari antrean; kalau belum ada, kosongkan.
        if self.is_muse:
            from handler.muse_llm import MuseAnswerPending

            try:
                return self.muse_client.ask(prompt).strip()
            except MuseAnswerPending as e:
                logger.warning(f"[ShortAnswer] Jawaban Muse belum tersedia (queue_id: {e.queue_id})")
                return ""

        for attempt in range(1, 4):
            try:
                resp = self.primary_client.chat.completions.create(
                    model=self.primary_model,
                    messages=[
                        {"role": "system", "content": "You are a precise test solver. Give only the exact short answer or number."},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.0,
                    timeout=20.0
                )
                return resp.choices[0].message.content.strip()
            except Exception as e:
                time.sleep(1)
        return ""

class QuizSolver:
    """Orkestrator state machine pengerjaan kuis V-Class otomatis."""

    def __init__(self, client: MoodleClient, quiz_id: str = "58", section_resources: Optional[List[Dict]] = None, progress_callback: Optional[Callable[[str], None]] = None, force_fast_mode: bool = False):
        self.client = client
        self.quiz_id = str(quiz_id)
        self.base_url = client.base_url
        self.progress_callback = progress_callback
        self.cancel_requested = False

        # 1. RAG Loader
        self.rag_loader = SectionRAGLoader(client, quiz_id, section_resources)
        self.context = self.rag_loader.load_context()

        # 2. LLM Engine
        self.llm_engine = LLMChoiceEngine(progress_callback=progress_callback)

        # 3. Dynamic Budgeter (Deteksi durasi dari detail kuis)
        quiz_detail = self.client.get_quiz_detail(self.quiz_id)
        duration_minutes = self._parse_duration(quiz_detail)
        self.budgeter = DeadlineBudgeter(duration_minutes)
        if force_fast_mode:
            self.budgeter.is_fast_mode = True
        logger.info(
            f"Kuis ID {self.quiz_id}: Terdeteksi durasi {duration_minutes} menit. "
            f"Mode: {'Fast Inference (Single Pass)' if self.budgeter.is_fast_mode else 'Self-Consistency (3-Pass Voting)'}. "
            f"Target submit minimal {int(self.budgeter.target_buffer_seconds)}s sebelum batas waktu."
        )

    def _parse_duration(self, quiz_detail: Dict) -> int:
        """
        Ekstrak durasi kuis dalam menit dari metadata Moodle.

        Urutan prioritas (penting — pernah salah baca 10 menit jadi 60):
          1. `time_limit_minutes` hasil parse div.quizinfo (paling akurat)
          2. fields["Durasi"] / fields["Waktu pengerjaan"]
          3. `quizinfo_text`
          4. `info` / `intro_text`
          5. default HANYA kalau semua kosong
        """
        # 1. Nilai terstruktur dari get_quiz_detail()
        tl = quiz_detail.get("time_limit_minutes")
        if isinstance(tl, int) and tl > 0:
            logger.info(f"Durasi terdeteksi dari quizinfo terstruktur: {tl} menit")
            return tl

        # 2-4. Fallback berurutan
        fields = quiz_detail.get("fields", {}) or {}
        candidates = [
            fields.get("Durasi") or "",
            fields.get("Waktu pengerjaan") or "",
            quiz_detail.get("quizinfo_text") or "",
            quiz_detail.get("info") or "",
            quiz_detail.get("intro_text") or "",
        ]
        for text in candidates:
            if not text:
                continue
            m = re.search(
                r"(\d+)\s*(?:menit|min\b|minutes?)", text, flags=re.IGNORECASE
            )
            if m:
                val = int(m.group(1))
                if 0 < val <= 600:
                    logger.info(f"Durasi terdeteksi dari teks: {val} menit ({text[:60]!r})")
                    return val

        logger.warning(
            "Durasi kuis TIDAK terdeteksi dari metadata mana pun. "
            "Default 60 menit dipakai — verifikasi manual disarankan."
        )
        return 60

    def start_or_resume_attempt(self) -> str:
        """Memulai attempt baru atau menyambung attempt yang sedang berjalan."""
        view_url = f"{self.base_url}/mod/quiz/view.php?id={self.quiz_id}"
        resp = self.client.session.get(view_url)
        soup = BeautifulSoup(resp.text, "html.parser")

        # Cek jika ada attempt aktif yang bisa dilanjutkan
        for a in soup.find_all("a", href=True):
            if "attempt.php" in a["href"]:
                logger.info(f"Melanjutkan attempt aktif yang sudah ada: {a['href']}")
                return urljoin(view_url, a["href"])

        # Cek form startattempt.php
        start_form = None
        for f in soup.find_all("form"):
            action = f.get("action", "")
            if "startattempt.php" in action:
                start_form = f
                break

        if not start_form:
            raise RuntimeError(f"Tidak ditemukan tombol/form startattempt pada Kuis ID {self.quiz_id}")

        post_url = urljoin(view_url, start_form.get("action"))
        payload = {}
        for inp in start_form.find_all("input"):
            name = inp.get("name")
            val = inp.get("value", "")
            if name:
                payload[name] = val

        payload["cmid"] = self.quiz_id
        if "_qf__mod_quiz_form_preflight_check_form" not in payload:
            payload["_qf__mod_quiz_form_preflight_check_form"] = "1"
        payload["submitbutton"] = "Mulai mengerjakan"
        payload.pop("cancel", None)

        logger.info(f"Mengirim request start attempt ke {post_url}...")
        res = self.client.session.post(post_url, data=payload)
        logger.info(f"Attempt dimulai, mendarat di: {res.url}")
        return res.url

    def parse_attempt_page(self, html: str, current_url: str) -> Dict:
        """Parse form dan kontainer pertanyaan pada halaman attempt."""
        soup = BeautifulSoup(html, "html.parser")
        form = soup.find("form", id="responseform")
        if not form:
            form = soup.find("form", action=lambda a: a and "processattempt.php" in a)

        if not form:
            return {"type": "summary", "soup": soup}

        action_url = urljoin(current_url, form.get("action"))
        form_hidden = {}
        for inp in form.find_all("input"):
            itype = inp.get("type", "").lower()
            name = inp.get("name")
            if itype in ["hidden", "submit"] and name:
                form_hidden[name] = inp.get("value", "")

        # === PRE-FLIGHT VALIDATION: DETEKSI SOAL ESSAY / MANUAL GRADED ===
        # Moodle question class: 'que essay', 'manualgraded'
        # Sekarang didukung otomatis via solve_essay_question!
        questions = []
        for q_div in soup.find_all("div", class_=lambda c: c and "que" in c.split()):
            q_id = q_div.get("id", "")
            qno_span = q_div.find("span", class_="qno")
            q_num = qno_span.get_text().strip() if qno_span else q_id

            qtext_div = q_div.find("div", class_="qtext")
            q_text = qtext_div.get_text(separator=" ", strip=True) if qtext_div else ""

            seq_inp = q_div.find("input", {"name": lambda n: n and "sequencecheck" in n})
            seq_name = seq_inp.get("name") if seq_inp else None
            seq_val = seq_inp.get("value") if seq_inp else None

            # Deteksi tipe soal spesifik
            q_classes = q_div.get("class", [])
            is_essay = any("essay" in c for c in q_classes)
            is_shortanswer = any("shortanswer" in c or "numerical" in c for c in q_classes)

            options = []
            radio_name = None
            essay_name = None
            shortanswer_name = None

            if is_essay:
                # Textarea untuk esai
                textarea = q_div.find("textarea")
                if textarea:
                    essay_name = textarea.get("name")
                else:
                    # Kadang textarea ada di dalam editor div
                    for inp_t in q_div.find_all(["textarea", "div"], class_=lambda c: c and "editor" in c):
                        if inp_t.name == "textarea":
                            essay_name = inp_t.get("name")
                            break
                if not essay_name and seq_name:
                    # Fallback ke format baku Moodle: q176588:1_answer
                    prefix = seq_name.split("_:")[0]
                    essay_name = f"{prefix}_answer"

            elif is_shortanswer:
                text_inp = q_div.find("input", {"type": "text"})
                if text_inp:
                    shortanswer_name = text_inp.get("name")
                elif seq_name:
                    prefix = seq_name.split("_:")[0]
                    shortanswer_name = f"{prefix}_answer"

            # 1. Parsing Soal Pilihan Ganda Standar (Radio r0/r1)
            for r_div in q_div.find_all("div", class_=lambda c: c and re.match(r"^r[0-1]$", c)):
                radio = r_div.find("input", {"type": "radio"})
                if radio:
                    radio_name = radio.get("name")
                    val = radio.get("value")
                    label = r_div.find("label")
                    if label:
                        label_text = label.get_text(separator=" ", strip=True)
                    else:
                        label_text = r_div.get_text(separator=" ", strip=True)

                    letter_match = re.search(r"^([a-dA-D])\.", label_text)
                    letter = letter_match.group(1).upper() if letter_match else ""
                    options.append({
                        "letter": letter,
                        "value": val,
                        "text": label_text,
                    })

            # 2. Parsing Soal Tipe Matching / Dropdown Table (Select options)
            select_controls = []
            for tr in q_div.find_all("tr"):
                sel_elem = tr.find("select")
                if sel_elem:
                    s_name = sel_elem.get("name")
                    s_opts = []
                    for opt in sel_elem.find_all("option"):
                        o_val = opt.get("value")
                        o_txt = opt.get_text(strip=True)
                        if o_val and o_val != "0" and o_txt.lower() != "pilih...":
                            s_opts.append({"value": o_val, "text": o_txt})
                    
                    row_td = tr.find("td", class_="text") or tr.find(["th", "td"])
                    row_prompt = row_td.get_text(separator=" ", strip=True) if row_td else ""
                    select_controls.append({
                        "name": s_name,
                        "prompt": row_prompt,
                        "options": s_opts
                    })

            questions.append({
                "id": q_id,
                "num": q_num,
                "text": q_text,
                "is_essay": is_essay,
                "is_shortanswer": is_shortanswer,
                "essay_name": essay_name,
                "shortanswer_name": shortanswer_name,
                "radio_name": radio_name,
                "options": options,
                "select_controls": select_controls,
                "seq_name": seq_name,
                "seq_val": seq_val,
            })

        next_btn = form.find("input", {"name": "next"})
        next_btn_val = next_btn.get("value") if next_btn else "Halaman selanjutnya"

        return {
            "type": "attempt",
            "action_url": action_url,
            "hidden_fields": form_hidden,
            "questions": questions,
            "next_btn_val": next_btn_val,
        }

    def solve_entire_quiz(self) -> Dict:
        """Eksekusi alur pengerjaan kuis menyeluruh dengan proteksi deadline & self-healing."""
        logger.info(f"=== MEMULAI PENGERJAAN KUIS ID {self.quiz_id} ===")

        # PREFLIGHT: pastikan ada LLM hidup SEBELUM attempt dimulai.
        # Attempt yang terbakar tanpa jawaban tidak bisa diulang di banyak kuis.
        provider = self.llm_engine.health_check()
        if provider is None:
            logger.error(
                "PREFLIGHT GAGAL: tidak ada provider LLM hidup (primary & fallback down). "
                "Attempt TIDAK dimulai agar tidak terbuang."
            )
            if self.progress_callback:
                self.progress_callback("Tidak ada AI yang hidup - attempt tidak dimulai", "aborted")
            return {
                "quiz_id": self.quiz_id,
                "status": "aborted",
                "reason": "Tidak ada provider LLM hidup (primary & fallback down) - attempt tidak dibakar",
                "total_answered": 0,
                "review_info": ["Status: Dibatalkan pra-attempt | Alasan: LLM tidak tersedia"],
            }

        current_url = self.start_or_resume_attempt()

        all_answers_log = []
        page_count = 0
        summary_url = ""
        summary_html = ""
        emergency_triggered = False

        try:
            while True:
                # 0. Cek apakah ada pembatalan manual dari user (Emergency Early Submit)
                if getattr(self, "cancel_requested", False):
                    logger.warning("USER CANCEL DETECTED: Memaksa Early Submit untuk menyelamatkan attempt...")
                    if self.progress_callback:
                        self.progress_callback("Dibatalkan user: Memaksa submit jawaban...", "early_submit")
                    emergency_triggered = True
                    break

                # 1. Cek Emergency Flush sebelum akses halaman baru
                if self.budgeter.is_emergency():
                    logger.warning("EMERGENCY FLUSH: Sisa waktu < 60 detik! Langsung menuju summary untuk final submit...")
                    emergency_triggered = True
                    break

                page_count += 1
                rem_sec = self.budgeter.get_remaining_seconds()
                logger.info(f"\n--- Halaman {page_count} (Sisa Waktu: {rem_sec:.1f}s) : {current_url} ---")

                resp = self.client.session.get(current_url)
                parsed = self.parse_attempt_page(resp.text, current_url)

                if parsed.get("type") == "unsupported_question_type":
                    reason = parsed.get("reason", "Tipe soal tidak didukung")
                    logger.warning(f"PRE-FLIGHT ABORT: {reason}")
                    if self.progress_callback:
                        self.progress_callback(f"Kuis dibatalkan otomatis: {reason}", "aborted")
                    return {
                        "quiz_id": self.quiz_id,
                        "status": "aborted",
                        "reason": reason,
                        "total_answered": 0,
                        "review_info": [f"Status: Dibatalkan otomatis | Alasan: {reason}"]
                    }

                if parsed["type"] == "summary" or "summary.php" in current_url:
                    logger.info("Mencapai halaman summary.php.")
                    summary_url = current_url
                    summary_html = resp.text
                    break

                action_url = parsed["action_url"]
                payload = dict(parsed["hidden_fields"])
                payload["next"] = parsed["next_btn_val"]

                questions = parsed["questions"]
                logger.info(f"Ditemukan {len(questions)} soal pada halaman {page_count}.")

                for q_idx, q in enumerate(questions, 1):
                    # Cek User Cancel di tengah soal
                    if getattr(self, "cancel_requested", False):
                        logger.warning("USER CANCEL DETECTED di tengah soal! Menghentikan inferensi untuk final submit...")
                        emergency_triggered = True
                        break

                    # Cek Emergency Flush sebelum jawab tiap nomor
                    if self.budgeter.is_emergency():
                        logger.warning("EMERGENCY FLUSH aktif di tengah soal! Menghentikan inferensi untuk final submit...")
                        emergency_triggered = True
                        break

                    q_num = q["num"]
                    q_text = q["text"]
                    options = q.get("options") or []
                    select_controls = q.get("select_controls") or []
                    is_essay = q.get("is_essay", False)
                    is_shortanswer = q.get("is_shortanswer", False)

                    if self.progress_callback:
                        self.progress_callback(f"Sedang mengerjakan soal #{q_num}...", "dalam proses")

                    budget_q = self.budgeter.get_question_budget(len(questions) - q_idx + 1)
                    logger.info(f"\n[Soal #{q_num}] Budget: {budget_q:.1f}s | Tipe: essay={is_essay} short={is_shortanswer} select={len(select_controls)} radio={len(options)} | {q_text[:100]}...")

                    sel_val, sel_letter, reasoning, meta = "", "", "", {}

                    # ===== A. SOAL ESSAY / URAIAN =====
                    if is_essay:
                        essay_ans = self.llm_engine.solve_essay_question(
                            q_num=q_num, q_text=q_text, context=self.context
                        )
                        if q.get("essay_name") and essay_ans:
                            payload[q["essay_name"]] = essay_ans
                            # Moodle wajibkan answerformat (1 = HTML)
                            payload[q["essay_name"].replace("_answer", "_answerformat")] = "1"
                        sel_val, sel_letter = essay_ans, "ESSAY"
                        reasoning = "Jawaban esai disusun dari materi perkuliahan."
                        meta = {"mode": "essay", "chars": len(essay_ans)}
                        logger.info(f"  ==> Jawaban Esai disusun ({len(essay_ans)} karakter)")

                    # ===== B. SOAL ISIAN SINGKAT / NUMERIK =====
                    elif is_shortanswer:
                        short_ans = self.llm_engine.solve_shortanswer_question(
                            q_num=q_num, q_text=q_text, context=self.context
                        )
                        if q.get("shortanswer_name") and short_ans:
                            payload[q["shortanswer_name"]] = short_ans
                        sel_val, sel_letter = short_ans, "SHORT"
                        reasoning = "Jawaban isian singkat disusun dari materi."
                        meta = {"mode": "shortanswer"}
                        logger.info(f"  ==> Jawaban Isian Singkat: {short_ans}")

                    # ===== C. SOAL MATCHING / DROPDOWN TABLE =====
                    elif select_controls:
                        match_answers = self.llm_engine.solve_match_controls(
                            q_num=q_num, q_text=q_text, controls=select_controls,
                            context=self.context, is_fast_mode=self.budgeter.is_fast_mode
                        )
                        for ctrl_name, ctrl_val in match_answers.items():
                            if ctrl_val:
                                payload[ctrl_name] = ctrl_val
                        sel_val = "; ".join(f"{k.split('_')[-1]}={v}" for k, v in match_answers.items())
                        sel_letter = "MATCH"
                        reasoning = "Setiap dropdown dicocokkan dengan materi."
                        meta = {"mode": "match", "count": len(match_answers)}
                        logger.info(f"  ==> Jawaban Matching: {len(match_answers)} dropdown terisi")

                    # ===== D. SOAL PILIHAN GANDA (MULTICHOICE / TRUEFALSE) =====
                    elif options:
                        sel_val, sel_letter, reasoning, meta = self.llm_engine.get_best_choice(
                            q_num=q_num,
                            q_text=q_text,
                            options=options,
                            context=self.context,
                            is_fast_mode=self.budgeter.is_fast_mode,
                        )
                        logger.info(f"  ==> Jawaban Terpilih: Opsi {sel_letter} (Val: {sel_val}) [{meta.get('confidence', '-')}]")
                        if q.get("radio_name") and sel_val:
                            payload[q["radio_name"]] = sel_val

                    else:
                        logger.warning(f"  ==> Soal #{q_num} TIDAK DIKENALI tipe/opsinya. Dilewati.")
                        if self.progress_callback:
                            self.progress_callback(f"Soal #{q_num} dilewati (tipe tidak dikenali)", "dilewati")
                        continue

                    if self.progress_callback:
                        self.progress_callback(f"Soal #{q_num} selesai dijawab ({sel_letter})", "berhasil")

                    if q.get("seq_name") and q.get("seq_val"):
                        payload[q["seq_name"]] = q["seq_val"]

                    all_answers_log.append({
                        "number": q_num,
                        "question": q_text,
                        "selected_option": sel_letter,
                        "selected_value": sel_val,
                        "reasoning": reasoning,
                        "metadata": meta,
                    })

                # Submit halaman saat ini
                logger.info(f"Mengirim jawaban halaman {page_count} ke {action_url}...")
                post_resp = self.client.session.post(action_url, data=payload)
                current_url = post_resp.url

                if "summary.php" in current_url or emergency_triggered:
                    logger.info("Mendarat di halaman summary.php setelah submit.")
                    summary_url = current_url
                    summary_html = post_resp.text
                    break

            # Jika emergency flush terjadi sebelum summary diperoleh
            if not summary_html:
                logger.info("Mengambil halaman summary secara langsung...")
                m_att = re.search(r"attempt=(\d+)", current_url)
                att_id = m_att.group(1) if m_att else ""
                sum_req_url = f"{self.base_url}/mod/quiz/summary.php?attempt={att_id}"
                resp_sum = self.client.session.get(sum_req_url)
                summary_url = resp_sum.url
                summary_html = resp_sum.text

            # Verifikasi status jawaban di Summary
            logger.info("\n=== Memverifikasi Status Jawaban di Summary ===")
            soup_sum = BeautifulSoup(summary_html, "html.parser")
            sum_table = soup_sum.find("table", class_="quizattemptsummary")
            unanswered = 0
            if sum_table:
                for row in sum_table.find_all("tr"):
                    cells = [c.get_text().strip() for c in row.find_all(["th", "td"])]
                    if len(cells) >= 2:
                        logger.info(f"  {cells[0]}: {cells[1]}")
                        if "belum" in cells[1].lower():
                            unanswered += 1

            logger.info(f"Verifikasi selesai: {unanswered} soal belum terjawab.")

            # Final submit: processattempt.php with finishattempt=1
            logger.info("\n=== Mengirimkan Hasil Akhir (Submit All and Finish) ===")
            finish_form = None
            for f in soup_sum.find_all("form"):
                if "processattempt.php" in f.get("action", ""):
                    finish_form = f
                    break

            if not finish_form:
                modal_form = soup_sum.find("div", class_="modal")
                if modal_form:
                    finish_form = modal_form.find("form")

            final_post_url = f"{self.base_url}/mod/quiz/processattempt.php"
            attempt_id_match = re.search(r"attempt=(\d+)", summary_url)
            attempt_id = attempt_id_match.group(1) if attempt_id_match else ""

            sesskey_m = re.search(r'name="sesskey" value="([^"]+)"', summary_html)
            sesskey = sesskey_m.group(1) if sesskey_m else ""

            finish_payload = {
                "attempt": attempt_id,
                "finishattempt": "1",
                "timeup": "0",
                "slots": "",
                "sesskey": sesskey,
            }

            if finish_form:
                for inp in finish_form.find_all("input"):
                    name = inp.get("name")
                    val = inp.get("value", "")
                    if name:
                        finish_payload[name] = val
                finish_payload["finishattempt"] = "1"
                final_post_url = urljoin(summary_url, finish_form.get("action"))

            if self.progress_callback:
                self.progress_callback("Menyerahkan seluruh lembar jawaban ke V-Class...", "submitting")

            final_res = self.client.session.post(final_post_url, data=finish_payload)
            logger.info(f"Final submit landed at: {final_res.url}")

            if self.progress_callback:
                self.progress_callback("Kuis berhasil disubmit ke V-Class", "berhasil")

            # Review results
            soup_rev = BeautifulSoup(final_res.text, "html.parser")
            rev_info = []
            for tr in soup_rev.find_all("tr"):
                row_text = " | ".join(c.get_text().strip() for c in tr.find_all(["th", "td"]))
                if row_text:
                    rev_info.append(row_text)

            result_summary = {
                "quiz_id": self.quiz_id,
                "attempt_id": attempt_id,
                "total_answered": len(all_answers_log),
                "unanswered": unanswered,
                "emergency_triggered": emergency_triggered,
                "answers": all_answers_log,
                "review_info": rev_info,
                "final_url": final_res.url,
            }

            # Simpan report JSON
            report_file = config.BASE_DIR / f"quiz_{self.quiz_id}_result.json"
            with open(report_file, "w", encoding="utf-8") as f:
                json.dump(result_summary, f, indent=2, ensure_ascii=False)
            logger.info(f"Laporan lengkap kuis tersimpan di: {report_file}")

            # Simpan rekap teks format resmi
            txt_report_path = config.OUTPUT_DIR / f"hasil_kuis_id_{self.quiz_id}.txt"
            with open(txt_report_path, "w", encoding="utf-8") as f:
                f.write("=" * 70 + "\n")
                f.write("REKAP PENGERJAAN KUIS V-CLASS GUNADARMA\n")
                f.write(f"Mata Kuliah : {self.rag_loader.course_title}\n")
                f.write(f"Section     : {self.rag_loader.section_title}\n")
                f.write(f"Kuis ID     : {self.quiz_id}\n")
                f.write(f"Mahasiswa   : {self.client.user_fullname}\n")
                f.write(f"Attempt ID  : {attempt_id}\n")
                f.write(f"Total Soal  : {len(all_answers_log)}\n")
                f.write(f"Emergency   : {'YA (Flush Aktif)' if emergency_triggered else 'Tidak (Normal)'}\n")
                f.write("=" * 70 + "\n\n")
                for item in all_answers_log:
                    f.write(f"Soal {item['number']}: {item['question']}\n")
                    f.write(f"Jawaban Dipilih: {item['selected_option']}\n")
                    f.write(f"Alasan / Referensi: {item['reasoning']}\n")
                    meta = item.get("metadata", {})
                    f.write(f"Metode Inferensi: {meta.get('mode', '-')} ({meta.get('confidence', '-')})\n")
                    f.write("-" * 50 + "\n")
            logger.info(f"Rekap teks tersimpan di: {txt_report_path}")

            # Catat ke laporan konsolidasi harian (.txt terpadu)
            try:
                append_task_report(
                    materi=f"{self.rag_loader.course_title} - {self.rag_loader.section_title}",
                    task_title=f"Kuis ID {self.quiz_id}",
                    task_type="quiz",
                    soal_dan_jawaban=all_answers_log,
                    notes=f"Attempt ID: {attempt_id} | Selesai submit final | Sisa Waktu Aman",
                )
                logger.info("Berhasil mencatat kuis ke laporan konsolidasi harian (outputs/laporan_pengerjaan_YYYY-MM-DD.txt)")
            except Exception as err_lap:
                logger.warning(f"Gagal mencatat kuis ke laporan konsolidasi harian: {err_lap}")

            return result_summary

        finally:
            # Bersihkan materi unduhan ephemeral
            self.rag_loader.cleanup()


if __name__ == "__main__":
    target_id = sys.argv[1] if len(sys.argv) > 1 else "576"
    client = MoodleClient()
    client.login()
    solver = QuizSolver(client, quiz_id=target_id)
    res = solver.solve_entire_quiz()
    print("\n" + "=" * 50)
    print("HASIL AKHIR PENGERJAAN KUIS:")
    print("=" * 50)
    for r in res.get("review_info", []):
        print(r)
