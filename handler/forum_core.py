"""
V-Class Forum Handler Automation (mod/forum)
--------------------------------------------
Mendukung:
1. Filter Cerdas Forum Tugas vs Pengumuman:
   - Forum pengumuman (read-only, 0 diskusi, tanpa form post) otomatis di-skip.
   - Forum diskusi aktif diproses secara cerdas.
2. Section RAG Context:
   - Mengambil konteks materi perkuliahan dari section terkait untuk dasar argumen/diskusi.
3. Generator Tanggapan Akademik (150-250 kata):
   - Menghasilkan respon berbobot, sopan, dan akademis via LLM (Primary 9Router + Fallback failover).
4. MARKER WAJIB (Sesuai Spec Proyek):
   - Setiap postingan dan laporan forum mutlak menyertakan:
     "* Forum function still in development"
5. Auto-Form Scraper & Submission Protocol:
   - Auto-capture sesskey, reply, forum id, dan hidden tokens (_qf__) dari form /mod/forum/post.php.
6. Verifikasi & Laporan:
   - Verifikasi keaktifan postingan di discuss.php.
   - Dicatat ke laporan konsolidasi harian (outputs/laporan_pengerjaan_YYYY-MM-DD.txt).
"""

import os
import re
import sys
import json
import time
import html
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Callable
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from openai import OpenAI

import config
from moodle import MoodleClient
from laporan_consolidator import append_task_report

logger = logging.getLogger("forum_handler")
logger.setLevel(logging.INFO)
logger.propagate = False

formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
LOG_FILE = config.BASE_DIR / "run_log.txt"

if not any(isinstance(h, logging.FileHandler) for h in logger.handlers):
    fh = logging.FileHandler(str(LOG_FILE), encoding="utf-8", mode="a")
    fh.setFormatter(formatter)
    logger.addHandler(fh)

if not any(isinstance(h, logging.StreamHandler) for h in logger.handlers):
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(formatter)
    logger.addHandler(ch)


class ForumHandler:
    MANDATORY_MARKER = "* Forum function still in development"

    @staticmethod
    def clean_prompt_text(text: str) -> str:
        """Bersihkan teks dari whitespace, tag, dan elemen navigasi Moodle."""
        if not text:
            return ""
        t = re.sub(r"(?i)tautan permanen|tampilkan induk|show parent|permanent link", "", text)
        t = t.strip()
        return t

    @staticmethod
    def is_valid_instruction(text: str) -> bool:
        """
        Validasi apakah teks instruksi dosen benar-benar memiliki pertanyaan/instruksi tugas.
        Menolak teks kosong, cuma whitespace, atau cuma simbol/titik/strip/filler.
        """
        clean = ForumHandler.clean_prompt_text(text)
        alphanumeric_chars = re.findall(r"[a-zA-Z0-9]", clean)
        # Menolak jika kurang dari 15 karakter huruf/angka bermakna
        if len(alphanumeric_chars) < 15:
            return False
        # Menolak filler umum
        if clean in [".", "..", "...", "-", "--", "_", "None", "none", "test", "tes"]:
            return False
        return True

    def __init__(self, client: MoodleClient, forum_id: str, section_resources: Optional[List[Dict]] = None):
        self.client = client
        self.forum_id = str(forum_id)
        self.base_url = client.base_url
        self.section_resources = section_resources or []

        # AI Clients. Mode Muse: tanpa API key, tanpa OpenAI client, supaya
        # init tidak crash saat LLM_API_KEY kosong. Jalur openai/gemini di
        # bawah tidak berubah.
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

    def _call_llm(self, prompt: str) -> str:
        """Panggil LLM dengan auto-reconnect (timeout 45s, maks 3 attempt) sebelum failover ke provider cadangan."""
        # Mode Muse: prompt masuk antrean, jawaban dibaca dari muse_answers/.
        # Kalau jawaban belum ada, MuseAnswerPending dilempar (jangan mengarang
        # tanggapan forum). Instruksi kosong sudah ditolak sebelum sampai ke
        # sini oleh is_valid_instruction di process_forum / generate_response.
        if self.is_muse:
            return self.muse_client.ask(prompt)

        max_primary_attempts = 3
        last_prim_err = None

        for attempt in range(1, max_primary_attempts + 1):
            try:
                if attempt > 1:
                    wait_sec = 2 * (attempt - 1)
                    logger.warning(
                        f"[Forum Primary] Reconnecting attempt {attempt}/{max_primary_attempts} "
                        f"(jeda {wait_sec}s karena error: {last_prim_err})..."
                    )
                    time.sleep(wait_sec)
                    self.primary_client = OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY)

                resp = self.primary_client.chat.completions.create(
                    model=self.primary_model,
                    messages=[
                        {"role": "system", "content": "Anda adalah mahasiswa aktif yang berpartisipasi dalam forum diskusi akademik universitas. Tulis tanggapan dalam Bahasa Indonesia formal, berbobot, dan santun."},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.4,
                    timeout=45.0
                )
                return resp.choices[0].message.content.strip()
            except Exception as e_prim:
                last_prim_err = e_prim
                logger.warning(f"Primary LLM ({self.primary_model}) attempt {attempt}/{max_primary_attempts} gagal untuk forum: {e_prim}")

        if self.has_fallback and self.fallback_client:
            logger.info(f"Primary gagal setelah 3x attempt. Mengaktifkan Fallback LLM: {config.FALLBACK_LLM_PROVIDER} ({self.fallback_model})...")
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
                            {"role": "system", "content": "Anda adalah mahasiswa aktif yang berpartisipasi dalam forum diskusi akademik universitas. Tulis tanggapan dalam Bahasa Indonesia formal, berbobot, dan santun."},
                            {"role": "user", "content": prompt}
                        ],
                        temperature=0.4,
                        timeout=45.0
                    )
                    return resp_fb.choices[0].message.content.strip()
                except Exception as e_fb:
                    logger.error(f"Fallback LLM ({self.fallback_model}) attempt {fb_attempt}/2 juga gagal: {e_fb}")

        raise RuntimeError(f"Gagal memanggil semua provider LLM untuk forum: {last_prim_err}")

    def generate_response(self, topic_title: str, topic_prompt: str, context_materials: str) -> str:
        """Hasilkan tanggapan forum berbobot 150-250 kata + marker wajib."""
        # Instruksi kosong / hanya simbol ditolak SEBELUM memanggil LLM/Muse.
        if not self.is_valid_instruction(topic_prompt):
            raise ValueError(
                "Instruksi dosen kosong atau tidak valid; tanggapan forum tidak dibuat."
            )
        prompt = f"""Mata Kuliah / Topik Forum:
{topic_title}

Instruksi Dosen / Pemantik Diskusi:
{topic_prompt}

Referensi Materi Perkuliahan Terkait:
----------------------------------------
{context_materials[:15000] if context_materials else "(Gunakan wawasan domain akademik terkait)"}
----------------------------------------

Tugas:
Tuliskan 1 tanggapan diskusi yang komprehensif, akademis, dan terstruktur (panjang sekitar 150 - 250 kata) dalam Bahasa Indonesia.
Awali dengan menyapa dosen/rekan diskusi, sampaikan pandangan analitis Anda berdasarkan materi kuliah, dan berikan contoh konkret atau kesimpulan ringkas.

JANGAN menambahkan markdown backticks code blocks. Tulis teks paragraf mengalir saja."""

        raw_response = self._call_llm(prompt)

        # Tempelkan Marker Wajib
        clean_text = raw_response.strip()
        if not clean_text.endswith(self.MANDATORY_MARKER):
            clean_text = f"{clean_text}\n\n{self.MANDATORY_MARKER}"

        return clean_text

    def extract_form_hidden_fields(self, form_soup) -> Tuple[str, Dict[str, str]]:
        """Ekstrak action URL dan semua input field (hidden/submit) dari form Moodle."""
        action = form_soup.get("action", "")
        payload = {}
        for inp in form_soup.find_all("input"):
            name = inp.get("name")
            val = inp.get("value", "")
            if name:
                payload[name] = val
        return action, payload

    def process_forum(self, mode: str = "auto", progress_callback = None) -> Dict:
        """
        Alur pengerjaan forum:
        1. Inspeksi detail forum.
        2. Jika forum pengumuman read-only -> SKIP.
        3. Jika ada diskusi aktif -> periksa apakah sudah pernah posting.
        4. Jika belum -> susun tanggapan (RAG) -> submit form /mod/forum/post.php.
        """
        if progress_callback:
            progress_callback(f"Memeriksa detail Forum ID {self.forum_id}...")
        logger.info(f"=== MEMERIKSA FORUM ID {self.forum_id} ===")
        detail = self.client.get_forum_detail(self.forum_id, self.section_resources)
        title = detail.get("title", f"Forum {self.forum_id}")

        # 1. Cek apakah forum pengumuman / read-only / batas waktu / sudah pernah direspon
        if detail.get("already_participated"):
            logger.info(f"Mahasiswa ({self.client.user_fullname}) terdeteksi sudah berpartisipasi di Forum ID {self.forum_id}.")
            return {
                "status": "already_submitted",
                "forum_id": self.forum_id,
                "title": title,
                "message": "Sudah pernah memberikan tanggapan di forum ini."
            }

        if detail.get("is_cutoff") or detail.get("is_all_locked"):
            logger.info(f"Forum '{title}' (ID: {self.forum_id}) batas waktu telah berakhir atau semua thread terkunci.")
            return {
                "status": "locked_or_expired",
                "forum_id": self.forum_id,
                "title": title,
                "message": "Batas waktu forum telah berakhir atau diskusi terkunci."
            }

        if detail.get("is_announcement") or not detail.get("is_postable"):
            if progress_callback:
                progress_callback(f"Forum '{title}' pengumuman read-only. Dilewati.")
            logger.info(f"Forum '{title}' (ID: {self.forum_id}) adalah pengumuman read-only. Melewati secara aman.")
            return {
                "status": "skipped_announcement",
                "forum_id": self.forum_id,
                "title": title,
                "message": "Forum pengumuman read-only (tidak ada tombol post/reply)."
            }

        # 2. Ambil konteks materi perkuliahan dari RAG
        context_materials = ""
        try:
            if progress_callback:
                progress_callback("Mengunduh materi kuliah untuk referensi forum...")
            from handler.quiz_solver import SectionRAGLoader
            rag_loader = SectionRAGLoader(self.client, self.forum_id, self.section_resources)
            context_materials = rag_loader.load_context()
            rag_loader.cleanup()
        except Exception as err_rag:
            logger.warning(f"Gagal memuat materi section untuk forum: {err_rag}")

        discussions = detail.get("discussions", [])

        # KASUS A: Membalas diskusi yang sudah dibuka dosen
        if discussions:
            for disc in discussions:
                disc_id = disc["id"]
                disc_title = disc["title"]
                disc_url = disc["url"]

                logger.info(f"Mengakses thread diskusi: '{disc_title}' (ID: {disc_id})...")
                resp_d = self.client.session.get(disc_url)
                soup_d = BeautifulSoup(resp_d.text, "html.parser")

                # Cek apakah mahasiswa sudah pernah membalas di thread ini (anti-duplikasi)
                user_idents = [
                    self.client.user_fullname.lower().strip(),
                    getattr(config, "STUDENT_NPM", "").strip().lower(),
                    getattr(config, "STUDENT_NAME", "").lower().strip()
                ]
                user_idents = [x for x in user_idents if x]

                def is_self_post(author_str: str) -> bool:
                    a_low = author_str.lower().strip()
                    return any(ident in a_low for ident in user_idents)

                authors = [a.get_text().strip() for a in soup_d.find_all("a", href=lambda h: h and "user/view.php" in h)]
                if any(is_self_post(aut) for aut in authors):
                    logger.info(f"Mahasiswa ({self.client.user_fullname}) sudah berpartisipasi di diskusi '{disc_title}'.")
                    return {
                        "status": "already_submitted",
                        "forum_id": self.forum_id,
                        "discussion_id": disc_id,
                        "title": disc_title,
                        "message": "Sudah pernah memberikan tanggapan di forum ini."
                    }

                # Ambil instruksi dosen dari isi spesifik post pertama (bukan seluruh article)
                first_post = soup_d.find("article", class_=lambda c: c and "forum-post" in c) or soup_d.find("div", class_="forumpost")
                content_box = (
                    first_post.find("div", class_="post-content-container")
                    or first_post.find("div", id=lambda i: i and "post-content-" in i)
                    or first_post.find("div", class_="post-message")
                    or first_post.find("div", class_="body-content-container")
                ) if first_post else None

                post_body_text = content_box.get_text(separator=" ", strip=True) if content_box else ""
                post_body_clean = self.clean_prompt_text(post_body_text)

                # Validasi apakah ada teks instruksi dosen yang bermakna
                prompt_text = ""
                if self.is_valid_instruction(post_body_clean):
                    prompt_text = post_body_clean
                elif self.is_valid_instruction(detail.get("intro_text", "")):
                    logger.info("Isi post dosen kosong/simbol saja, menggunakan deskripsi forum intro sebagai instruksi.")
                    prompt_text = detail.get("intro_text", "").strip()
                else:
                    logger.warning(
                        f"FORUM ABORT: Thread '{disc_title}' tidak memuat instruksi/pertanyaan valid dosen "
                        f"(isi: {repr(post_body_clean)}, intro: {repr(detail.get('intro_text'))}). "
                        f"Sistem TIDAK AKAN menjawab forum tanpa instruksi."
                    )
                    return {
                        "status": "empty_lecturer_prompt",
                        "forum_id": self.forum_id,
                        "discussion_id": disc_id,
                        "title": disc_title,
                        "message": "Dosen tidak menyertakan pertanyaan atau instruksi tugas di forum (isi kosong/hanya simbol). Pengerjaan dibatalkan demi keamanan."
                    }

                # Cari link reply dosen
                reply_a = soup_d.find("a", href=lambda h: h and "post.php" in h and "reply=" in h)
                if not reply_a:
                    logger.warning(f"Thread '{disc_title}' terkunci atau tidak memiliki tombol reply.")
                    continue

                reply_url = urljoin(disc_url, reply_a["href"])
                logger.info(f"Ditemukan form reply: {reply_url}")

                if progress_callback:
                    progress_callback("Menyusun argumen akademik via AI...", "dalam proses")

                # Generate tanggapan
                response_text = self.generate_response(disc_title, prompt_text, context_materials)
                logger.info(f"Tanggapan forum berhasil disusun ({len(response_text.split())} kata).")

                if mode == "auto":
                    if progress_callback:
                        progress_callback("Mengirimkan tanggapan ke thread forum...", "submitting")

                    # Ambil form reply
                    r_form_page = self.client.session.get(reply_url)
                    s_form = BeautifulSoup(r_form_page.text, "html.parser")
                    moodle_form = s_form.find("form", id="mform1") or s_form.find("form", action=lambda a: a and "post.php" in a)

                    if not moodle_form:
                        logger.error("Form posting reply tidak ditemukan.")
                        return {"status": "error", "message": "Form mform1 not found"}

                    action_url, payload = self.extract_form_hidden_fields(moodle_form)
                    post_action = urljoin(reply_url, action_url)

                    # Masukkan data pesan
                    payload["message[text]"] = response_text
                    payload["message[format]"] = "1"
                    if "subject" not in payload or not payload["subject"]:
                        payload["subject"] = f"Re: {disc_title}"
                    payload["submitbutton"] = "Kirim ke forum"

                    logger.info(f"Mengirimkan postingan forum ke {post_action}...")
                    submit_resp = self.client.session.post(post_action, data=payload)
                    logger.info(f"Submit reply forum mendarat di: {submit_resp.url}")

                    # Verifikasi postingan muncul
                    verify_resp = self.client.session.get(disc_url)
                    is_posted = (self.MANDATORY_MARKER in verify_resp.text) or (self.client.user_fullname in verify_resp.text)
                    logger.info(f"Verifikasi kehadiran postingan di thread: {'SUKSES' if is_posted else 'BELUM TAMPIL (Dalam moderasi/delay)'}")

                    if progress_callback:
                        progress_callback("Tanggapan forum berhasil terposting", "berhasil")

                    # Catat ke laporan konsolidasi harian
                    append_task_report(
                        materi=f"{detail.get('title')} - Thread: {disc_title}",
                        task_title=f"Forum ID {self.forum_id}",
                        task_type="forum",
                        soal_dan_jawaban=f"--- INSTRUKSI DISKUSI DOSEN ---\n{prompt_text}\n\n--- TANGGAPAN MAHASISWA ---\n{response_text}",
                        notes=f"Discussion ID: {disc_id} | Status: {'Terverifikasi Live' if is_posted else 'Submitted'}"
                    )

                    return {
                        "status": "success",
                        "forum_id": self.forum_id,
                        "discussion_id": disc_id,
                        "title": disc_title,
                        "is_verified": is_posted,
                        "response_text": response_text
                    }
                else:
                    logger.info("Mode DRAFT: Tanggapan disimpan, tidak diserahkan ke V-Class.")
                    return {
                        "status": "draft_saved",
                        "forum_id": self.forum_id,
                        "title": disc_title,
                        "response_text": response_text
                    }

        # KASUS B: Belum ada diskusi, tapi ada opsi 'Tambah topik baru'
        if detail.get("can_post"):
            logger.info("Forum mengizinkan mahasiswa membuat topik diskusi baru. Menyiapkan topik awal...")
            # Buat thread topik baru bila diminta
            # Untuk keamanan, kita beri status pending jika belum ada instruksi spesifik dosen
            return {
                "status": "standby_new_topic",
                "forum_id": self.forum_id,
                "title": title,
                "message": "Forum kosong, memerlukan inisiasi topik baru."
            }

        return {
            "status": "locked_or_expired",
            "forum_id": self.forum_id,
            "title": title,
            "message": "Tidak ada thread diskusi yang dapat dibalas (terkunci atau sudah lewat batas waktu)."
        }


if __name__ == "__main__":
    target_fid = sys.argv[1] if len(sys.argv) > 1 else "60"
    c = MoodleClient()
    c.login()
    fh_obj = ForumHandler(c, forum_id=target_fid)
    res = fh_obj.process_forum(mode="draft")
    print("\n" + "=" * 50)
    print("HASIL PEMERIKSAAN FORUM:")
    print("=" * 50)
    print(json.dumps(res, indent=2, ensure_ascii=False))
