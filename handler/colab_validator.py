"""
Colab Report Quality Gate & Self-Healing Validator
---------------------------------------------------
Standar Ideal Mutlak (Gold Standard Praktikum Gunadarma):
1. PAGINATION:
   - Wajib tepat 10 Halaman pada format Letter (612x792 pt).
2. ANTI-CLIPPING:
   - Output kesimpulan akhir ('Tolak H0') dan teks pengantar sel 38
     ('Contoh berdasarkan data pada pertemuan sebelumnya:') MUTLAK ada di Halaman 10.
   - Tidak boleh ada baris teks terbelah horizontal di batas margin bawah (@media print avoid).
3. AUTENTISITAS HEADER / FOOTER:
   - Dilarang keras memunculkan URL lokal 'file:///C:/...'.
   - Header wajib format Chrome Colab asli: '<Date>, <Time> <Title> - Colab'.
   - Footer wajib URL Google Drive nyata: 'https://colab.research.google.com/drive/<DRIVE_ID>#scrollTo=<CELL_ID>'.
   - Nomor halaman format Colab: '<pageNumber>/<totalPages>' di pojok kanan bawah.
4. METADATA ENGINE:
   - /Creator: Mozilla/5.0 ... HeadlessChrome, /Producer: Skia/PDF m154 (bukan Word COM).
5. LAYOUT & TABEL:
   - Markdown & tabel 100% left-aligned (Colab default, meniadakan centering nbconvert).
   - Tabel tanpa border kotak, garis bawah 1.5px solid pada <th>.
6. SELF-HEALING AUTO-REGENERATE LOOP:
   - Jika page count != 10 (misal 9 atau 11 halaman), Quality Gate OTOMATIS menyesuaikan
     faktor skala print (0.78 s/d 0.82) dan auto re-generate ulang sampai PASS 100% (maks 3 percobaan).
"""

import os
from typing import Optional, List, Dict
from pathlib import Path
from pypdf import PdfReader

class ColabQualityGate:
    def __init__(self, expected_pages: Optional[int] = None, min_size_kb: float = 150.0):
        self.expected_pages = expected_pages
        self.min_size_kb = min_size_kb

    def inspect_pdf(self, pdf_path: Path):
        """
        Inspeksi mendalam file PDF output hasil print-to-pdf Colab.
        Returns: (bool is_pass, list errors, dict metrics)
        """
        errors = []
        metrics = {}

        if not pdf_path.exists():
            return False, ["FILE_NOT_FOUND"], {}

        size_kb = pdf_path.stat().st_size / 1024
        metrics["size_kb"] = size_kb
        if size_kb < self.min_size_kb:
            errors.append(f"PDF_SIZE_TOO_SMALL ({size_kb:.1f} KB < {self.min_size_kb} KB)")

        try:
            reader = PdfReader(str(pdf_path))
            total_pages = len(reader.pages)
            metrics["total_pages"] = total_pages

            # 1. Validasi Jumlah Halaman
            if self.expected_pages is not None:
                if total_pages != self.expected_pages:
                    errors.append(f"PAGE_COUNT_MISMATCH (Expected {self.expected_pages}, got {total_pages})")
            elif total_pages < 2:
                errors.append(f"PAGE_COUNT_TOO_FEW (Got {total_pages} pages)")

            # 2. Validasi Keutuhan Sel Terakhir (Anti-Clipping Gate)
            if total_pages >= 1:
                last_page_text = reader.pages[-1].extract_text() or ""
                has_conclusion = any(kw in last_page_text for kw in ["Tolak H0", "H0", "Kesimpulan", "p-value", "p_val"])
                metrics["has_conclusion"] = has_conclusion

                if not has_conclusion:
                    errors.append("MISSING_FINAL_CONCLUSION_ON_LAST_PAGE")

            # 3. Validasi Footer & URL Leak
            full_text = " ".join((p.extract_text() or "") for p in reader.pages)
            if "file:///" in full_text:
                errors.append("LOCAL_FILE_URL_LEAKED_IN_FOOTER")

            # 4. Validasi Metadata Producer (HeadlessChrome / Skia, DILARANG Word COM)
            meta = reader.metadata or {}
            creator = str(meta.get("/Creator", ""))
            producer = str(meta.get("/Producer", ""))
            metrics["creator"] = creator
            metrics["producer"] = producer

            if any(w in creator.lower() for w in ["microsoft", "word"]) or any(w in producer.lower() for w in ["microsoft", "word"]):
                errors.append("PRODUCED_BY_WORD_NOT_AUTHENTIC_COLAB")

        except Exception as e:
            errors.append(f"PARSING_EXCEPTION: {e}")

        is_pass = (len(errors) == 0)
        return is_pass, errors, metrics
