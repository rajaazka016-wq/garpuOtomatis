import os
import re
import time
import logging
from pathlib import Path
from typing import Optional, List, Dict
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
# win32com / pythoncom sengaja TIDAK di-import di top-level: keduanya
# Windows-only dan membuat modul ini gagal di-import di Linux.
# Di-import lazy di dalam convert_docx_to_pdf() saja.
from pypdf import PdfReader
from openai import OpenAI
from google import genai
from google.genai import types

import config

logger = logging.getLogger("vclass_solver")

def extract_text_from_file(file_path: Path) -> str:
    """Extract readable text from PDF, DOCX, PPTX, IPYNB, or text file."""
    if not file_path.exists():
        return ""
    suffix = file_path.suffix.lower()
    text = ""
    try:
        if suffix == ".pdf":
            # Cek dulu apakah benar file PDF (magic %PDF)
            with open(file_path, "rb") as f:
                header = f.read(5)
            if header.startswith(b"%PDF"):
                reader = PdfReader(str(file_path))
                pages_text = [p.extract_text() or "" for p in reader.pages]
                text = "\n".join(pages_text)
            elif header.startswith(b"{\n") or header.startswith(b"{\r") or b'"cells"' in header:
                # File sebenarnya ipynb tapi dinamai .pdf
                from handler.quiz_solver import extract_ipynb_text
                text = extract_ipynb_text(file_path)
            elif header.startswith(b"PK"):
                # File zip / pptx / docx
                try:
                    from handler.quiz_solver import extract_pptx_text
                    text = extract_pptx_text(file_path)
                except Exception:
                    pass
        elif suffix in [".docx", ".doc"]:
            doc = docx.Document(str(file_path))
            text = "\n".join([p.text for p in doc.paragraphs if p.text.strip()])
        elif suffix in [".pptx", ".ppt"]:
            from handler.quiz_solver import extract_pptx_text
            text = extract_pptx_text(file_path)
        elif suffix == ".ipynb":
            from handler.quiz_solver import extract_ipynb_text
            text = extract_ipynb_text(file_path)
        elif suffix in [".txt", ".java", ".py", ".c", ".cpp", ".json", ".md", ".csv"]:
            text = file_path.read_text(encoding="utf-8", errors="ignore")
    except Exception as e:
        logger.error(f"Error extracting text from {file_path}: {e}")
    return text.strip()

def solve_with_llm(
    assignment_title: str,
    instructions: str,
    question_text: str,
    material_context: str,
    api_key: Optional[str] = None,
    model: Optional[str] = None
) -> str:
    """Solve assignment using configured LLM (Muse tanpa API key, 9router/OpenAI-compatible, atau native Gemini)."""
    model_name = model or config.LLM_MODEL
    provider = config.LLM_PROVIDER

    # Mode Muse: tanpa API key, tanpa LLM eksternal. Prompt masuk antrean
    # muse_queue/ dan jawaban dibaca dari muse_answers/ oleh Muse.
    # Kalau jawaban belum ada, MuseAnswerPending dilempar (jangan mengarang).
    if provider == "muse":
        from handler.muse_llm import MuseLLMClient

        logger.info("Solving via Muse (mode tanpa LLM eksternal, antrean file)...")
        return MuseLLMClient().ask(
            prompt=f"Judul Tugas: {assignment_title}\nPetunjuk Dosen: {instructions}\n\n"
                   f"Materi:\n{material_context[:12000] if material_context else 'Tidak ada materi terlampir.'}\n\n"
                   f"Soal:\n{question_text}",
            context="Asisten akademik Teknik Informatika Universitas Gunadarma. "
                    "Jawab rapi, akurat, sistematis, langkah demi langkah, bahasa Indonesia formal.",
        )

    key = api_key or config.LLM_API_KEY
    if not key:
        raise ValueError("API Key is not set. Please set LLM_API_KEY in .env or environment.")

    system_instruction = (
        "Anda adalah asisten akademik cerdas untuk mahasiswa Teknik Informatika Universitas Gunadarma. "
        "Tugas Anda adalah menyelesaikan tugas kuliah dengan sangat rapi, akurat, sistematis, dan terstruktur. "
        "Gunakan bahasa Indonesia yang formal, santun, dan mudah dipahami. "
        "Sertakan langkah-langkah pengerjaan secara rinci (step-by-step) untuk soal hitungan/matematika/pemrograman, "
        "dan penjelasan komprehensif untuk soal essay/teori. Berikan jawaban yang tepat dan langsung to-the-point."
    )

    prompt = f"""
=== INFORMASI TUGAS ===
Judul Tugas: {assignment_title}
Petunjuk Dosen: {instructions}

=== MATERI PERKULIAHAN (REFERENSI KONSEP) ===
{material_context[:12000] if material_context else "Tidak ada materi terlampir, gunakan pengetahuan umum akademik."}

=== SOAL / PERTANYAAN TUGAS ===
{question_text}

=== INSTRUKSI FORMAT OUTPUT ===
Susun jawaban dengan format:
1. Setiap nomor soal ditulis ulang secara ringkas.
2. Diikuti dengan 'Jawaban:' dan langkah pengerjaan yang jelas.
3. Gunakan formatting teks yang rapi dan mudah dibaca (gunakan penomoran atau poin-poin).
"""

    if provider == "gemini":
        logger.info(f"Solving via Google Gemini SDK (Model: {model_name})...")
        client = genai.Client(api_key=key)
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.3
            )
        )
        return response.text
    else:
        # Default: 9router / OpenAI-compatible endpoint with auto-reconnect (timeout 90s) & fallback
        logger.info(f"Solving via 9router / OpenAI-compatible API (Base: {config.LLM_BASE_URL}, Model: {model_name})...")
        max_primary_attempts = 3
        last_err = None

        for attempt in range(1, max_primary_attempts + 1):
            try:
                if attempt > 1:
                    wait_sec = 2 * (attempt - 1)
                    logger.warning(
                        f"[Primary 9router] Reconnecting attempt {attempt}/{max_primary_attempts} "
                        f"(jeda {wait_sec}s karena error: {last_err})..."
                    )
                    time.sleep(wait_sec)

                client = OpenAI(
                    base_url=config.LLM_BASE_URL,
                    api_key=key
                )
                response = client.chat.completions.create(
                    model=model_name,
                    messages=[
                        {"role": "system", "content": system_instruction},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.3,
                    timeout=90.0
                )
                return response.choices[0].message.content
            except Exception as e:
                last_err = e
                logger.warning(
                    f"Primary LLM ({model_name}) attempt {attempt}/{max_primary_attempts} gagal: {type(e).__name__}: {e}"
                )

        # Coba Fallback Provider jika tersedia
        has_fallback = bool(
            config.FALLBACK_LLM_API_KEY and config.FALLBACK_LLM_BASE_URL and config.FALLBACK_LLM_MODEL
        )
        if has_fallback:
            logger.info(
                f"Primary gagal setelah 3x attempt. Mengaktifkan Fallback: {config.FALLBACK_LLM_PROVIDER} ({config.FALLBACK_LLM_MODEL})..."
            )
            for fb_attempt in range(1, 3):
                try:
                    if fb_attempt > 1:
                        time.sleep(2)
                    fb_client = OpenAI(
                        base_url=config.FALLBACK_LLM_BASE_URL,
                        api_key=config.FALLBACK_LLM_API_KEY
                    )
                    fb_response = fb_client.chat.completions.create(
                        model=config.FALLBACK_LLM_MODEL,
                        messages=[
                            {"role": "system", "content": system_instruction},
                            {"role": "user", "content": prompt}
                        ],
                        temperature=0.3,
                        timeout=90.0
                    )
                    return fb_response.choices[0].message.content
                except Exception as e_fb:
                    logger.error(f"Fallback LLM ({config.FALLBACK_LLM_MODEL}) attempt {fb_attempt}/2 gagal: {type(e_fb).__name__}: {e_fb}")

        raise RuntimeError(f"Gagal memanggil LLM setelah 3x reconnect Primary & Fallback: {last_err}")

# Backward compatibility alias
solve_with_gemini = solve_with_llm

def classify_assignment_delivery_format(
    course_title: str,
    task_title: str,
    instructions: str,
    attached_files: List[str]
) -> str:
    """
    Deterministic Zero-LLM Intent Classifier.
    Menentukan format pengerjaan tugas secara deterministik tanpa memanggil LLM eksternal:
    - 'colab'       : Tugas praktikum, komputasi, atau notebook Python (.ipynb).
    - 'handwriting' : Tugas matematika/hitungan/pembuktian atau pengerjaan fisik di kertas
                      (buku tulis, binder, folio, selembar, foto, scan).
    - 'document'    : Makalah, resume materi, esai, laporan ketik biasa (.docx / .pdf).
    """
    attached_lower = [str(f).lower() for f in (attached_files or [])]
    combined_text = f"{course_title} {task_title} {instructions}".lower()

    # 1. Colab / Notebook (.ipynb)
    if any(f.endswith(".ipynb") for f in attached_lower) or ".ipynb" in combined_text or "google colab" in combined_text:
        logger.info("[Classifier] Terdeteksi notebook (.ipynb) / Colab -> COLAB")
        return "colab"

    # 2. Handwriting: instruksi tulis tangan ATAU tugas/mata kuliah matematika & hitungan
    hw_signals = [
        "tulis tangan", "tulisan tangan", "buku tulis", "kertas", "selembar",
        "folio", "binder", "foto", "scan", "camscanner", "cara ditulis",
        "ditulis lengkap", "pembuktian", "coretan", "tuliskan di",
        "lembar jawaban", "lembar kerja", "upload foto", "unggah foto"
    ]
    math_signals = [
        "matematika", "matlan", "mtk", "kalkulus", "aljabar", "statistika",
        "fisika", "diskrit", "metode numerik", "probabilitas", "logika matematika",
        "persamaan", "matriks", "determinan", "integral", "turunan",
        "diferensial", "vektor", "eigen", "hitunglah", "buktikan", "tentukan nilai"
    ]

    if any(sig in combined_text for sig in hw_signals) or any(m in combined_text for m in math_signals):
        logger.info(f"[Classifier] Terdeteksi sinyal tulis tangan / matematika -> HANDWRITING ({task_title})")
        return "handwriting"

    if "praktikum" in combined_text and ("python" in combined_text or "notebook" in combined_text or "colab" in combined_text):
        logger.info(f"[Classifier] Terdeteksi praktikum komputasi -> COLAB ({task_title})")
        return "colab"

    logger.info(f"[Classifier] Default format -> DOCUMENT ({task_title})")
    return "document"

def generate_solution_docx(
    output_path: Path,
    assignment_title: str,
    solution_text: str,
    student_name: str = config.STUDENT_NAME,
    student_npm: str = config.STUDENT_NPM,
    student_class: str = config.STUDENT_CLASS
) -> Path:
    """Generate a clean and professionally formatted Word document."""
    doc = docx.Document()

    # Page Margins (Normal 1 inch)
    sections = doc.sections
    for section in sections:
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1)
        section.right_margin = Inches(1)

    # Header / Title
    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run_title = title_p.add_run(assignment_title.upper())
    run_title.bold = True
    run_title.font.name = "Times New Roman"
    run_title.font.size = Pt(14)
    run_title.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D) # Gunadarma Navy

    # Student metadata table
    table = doc.add_table(rows=3, cols=3)
    table.alignment = WD_ALIGN_PARAGRAPH.CENTER
    table.autofit = True
    meta = [
        ("Nama", ":", student_name),
        ("NPM", ":", student_npm),
        ("Kelas", ":", student_class)
    ]
    for row_idx, (k, sep, v) in enumerate(meta):
        row = table.rows[row_idx]
        row.cells[0].paragraphs[0].add_run(k).bold = True
        row.cells[1].paragraphs[0].add_run(sep)
        row.cells[2].paragraphs[0].add_run(v)
        for cell in row.cells:
            cell.paragraphs[0].runs[0].font.name = "Times New Roman"
            cell.paragraphs[0].runs[0].font.size = Pt(11)

    doc.add_paragraph() # Spacing

    # Solution content
    paragraphs = solution_text.split("\n")
    for line in paragraphs:
        line_clean = line.strip()
        if not line_clean:
            continue
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing = 1.15
        p.paragraph_format.space_after = Pt(4)

        if re.match(r"^(#+|[0-9]+\.|\bSoal\b|\bJawaban\b|\bBagian\b)", line_clean, re.IGNORECASE):
            run = p.add_run(line_clean)
            run.bold = True
            run.font.name = "Times New Roman"
            run.font.size = Pt(12)
            if line_clean.startswith("#"):
                run.text = line_clean.lstrip("#").strip()
                run.font.size = Pt(13)
                run.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
        else:
            run = p.add_run(line_clean)
            run.font.name = "Times New Roman"
            run.font.size = Pt(12)

    doc.save(str(output_path))
    logger.info(f"DOCX solution generated at: {output_path}")
    return output_path

def convert_docx_to_pdf(docx_path: Path, pdf_path: Path) -> Path:
    """Convert .docx file to .pdf using native Word COM automation (Windows only)."""
    try:
        import win32com.client
        import pythoncom
    except ImportError as e:
        raise RuntimeError(
            "Konversi Word ke PDF butuh Microsoft Word (win32com/pythoncom) "
            "dan hanya tersedia di Windows. Di Linux/macOS fungsi ini tidak bisa jalan."
        ) from e
    pythoncom.CoInitialize()
    try:
        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        try:
            doc = word.Documents.Open(str(docx_path.resolve()))
            # 17 = wdFormatPDF
            doc.SaveAs(str(pdf_path.resolve()), FileFormat=17)
            doc.Close()
            logger.info(f"PDF converted successfully at: {pdf_path}")
        finally:
            word.Quit()
    finally:
        pythoncom.CoUninitialize()
    return pdf_path
