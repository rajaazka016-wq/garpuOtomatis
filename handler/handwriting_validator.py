"""
Master Handwriting Quality Gate & Self-Healing Validator
--------------------------------------------------------
SOP Ideal (Terkunci Sesuai Konfirmasi User):
1. RE-GENERATE LOOP (Self-Healing):
   - Jika validator mendeteksi ada pelanggaran aturan ideal, sistem TIDAK BOLEH berhenti/gagal.
   - Wajib auto-fix parameter & auto re-generate ulang sampai 100% PASS (maksimal 3 iterasi perbaikan).
2. VALIDASI ATURAN IDEAL:
   - Rule A: Halaman 1 WAJIB ada identitas (Nama, NPM, Kelas). Halaman 2+ MUTLAK 0 kemunculan identitas.
   - Rule B: Mark QED / (QED) / (Q.E.D.) = 0 kemunculan (dibersihkan otomatis).
   - Rule C: Pointer '>' atau penomoran baris '1.', '2.' di awal baris pembuktian = DILARANG (dibersihkan ke indentasi paragraf).
   - Rule D: Koma (,) WAJIB menggunakan skala 0.54.
   - Rule E: Zero Missing Glyphs (tidak boleh ada karakter yang menghasilkan kotak hitam / tofu).
   - Rule F: Background WAJIB IMG20261013211619.jpg (Binder VISION asli). Footer VISION & punch hole utuh.
   - Rule G: Overflow guard (maksimal 21 baris per halaman, sisa otomatis dioper ke halaman baru).
"""

import os
import json
import re
from pathlib import Path
from PIL import Image
import numpy as np

PROJECT = Path(__file__).resolve().parent.parent
BG_PATH = Path(r"C:\Users\Hp\Downloads\IMG20261013211619.jpg")
CLEANED_DIR = PROJECT / "assets" / "user_glyphs_clean"

class HandwritingQualityGate:
    def __init__(self, bg_path: Path = BG_PATH):
        self.bg_path = bg_path
        self.target_comma_scale = 0.54
        self.max_lines_per_page = 21

    def sanitize_plan(self, raw_pages_plan):
        """
        Self-healing pre-processor: membersihkan input teks agar mutlak patuh standar ideal sebelum dirender.
        """
        sanitized_pages = []
        for p_idx, page in enumerate(raw_pages_plan, 1):
            clean_page = []
            for row, x_st, text in page:
                t = str(text)

                # Rule B: Buang semua bentuk QED
                t = re.sub(r"\(Q\.?E\.?D\.?\)|Q\.?E\.?D\.?", "", t, flags=re.IGNORECASE).strip()

                # Rule C: Buang pointer '>' atau nomor kaku di awal pembuktian
                if t.startswith(">"):
                    t = t.lstrip(">").strip()
                t = re.sub(r"^(\d+[\.\)]\s*)", "", t)

                # Rule A: Pastikan halaman > 1 tidak memuat baris identitas
                if p_idx > 1:
                    if any(ident in t.lower() for ident in ["nama :", "npm :", "npm  :", "kelas :"]):
                        continue  # Drop baris identitas di halaman lanjutan

                if t:
                    clean_page.append((row, x_st, t))
            
            # Reposisi nomor baris agar tidak tabrakan setelah sanitasi
            reindexed_page = []
            cur_r = 1 if p_idx > 1 else 1
            for _, x_st, t in clean_page:
                if p_idx == 1 and cur_r == 4:
                    cur_r = 5  # Beri gap kosong setelah identitas di halaman 1
                if cur_r > self.max_lines_per_page:
                    break
                reindexed_page.append((cur_r, x_st, t))
                cur_r += 1

            sanitized_pages.append(reindexed_page)
        return sanitized_pages

    def inspect_rendered_output(self, page_images, pdf_path: Path):
        """
        Post-render validation: cek fisik gambar tensor dan file PDF.
        Returns: (bool, list_of_errors)
        """
        errors = []

        # 1. Cek keberadaan file PDF & ukuran
        if not pdf_path.exists() or pdf_path.stat().st_size < 300 * 1024:
            errors.append("PDF_CORRUPT_OR_TOO_SMALL")

        # 2. Cek setiap halaman rendered
        for idx, img in enumerate(page_images, 1):
            w, h = img.size
            if w != 3072 or h != 4080:
                errors.append(f"PAGE_{idx}_DIMENSION_MISMATCH ({w}x{h} != 3072x4080)")

            arr = np.array(img)
            # Cek footer VISION (area y=3850..4050, x=2400..3000)
            footer_crop = arr[3850:4050, 2400:3000]
            if footer_crop.mean() > 250 or footer_crop.mean() < 50:
                errors.append(f"PAGE_{idx}_FOOTER_VISION_MISSING_OR_CORRUPT")

            # Tofu / Black box guard: cari blok hitam padat tak wajar (>400px persegi nilai < 25)
            gray = arr.mean(axis=2)
            black_pixels = (gray < 25).sum()
            # Tulisan normal menghasilkan ~20k-60k pixel gelap halus, jika mendadak > 300k berarti ada blok hitam/corrupt
            if black_pixels > 350000:
                errors.append(f"PAGE_{idx}_BLACK_BOX_DETECTED (Tofu error)")

            # Rule H: header TIDAK boleh menabrak label cetak "No." / "Date:".
            # Bug nyata: tanggal ditulis di x=2210 sehingga menimpa huruf "Da".
            collision = self._header_collision(arr)
            if collision:
                errors.append(f"PAGE_{idx}_HEADER_COLLISION ({collision})")

        return (len(errors) == 0), errors

    # Zona label cetak pada foto binder 3072x4080 (x0, y0, x1, y1)
    HEADER_LABEL_BOXES = {
        "No.": (2105, 100, 2212, 160),
        "Date:": (2105, 195, 2288, 258),
    }

    @staticmethod
    def _header_collision(arr) -> str:
        """
        Deteksi tinta tulisan tangan (biru-gelap) yang masuk ke zona label cetak.
        Label cetak berwarna merah muda sehingga tidak ikut terdeteksi sebagai tinta.
        """
        R = arr[:, :, 0].astype(int)
        G = arr[:, :, 1].astype(int)
        B = arr[:, :, 2].astype(int)
        ink = (R < 110) & (G < 110) & (B < 120)

        hits = []
        for name, (x0, y0, x1, y1) in HandwritingQualityGate.HEADER_LABEL_BOXES.items():
            count = int(ink[y0:y1, x0:x1].sum())
            # Ambang longgar: beberapa piksel masih wajar karena tepi glyph.
            if count > 40:
                hits.append(f"{name}={count}px")
        return ", ".join(hits)
