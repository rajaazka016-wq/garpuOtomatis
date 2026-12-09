import os
import re
import sys
import json
import shutil
import argparse
import logging
from typing import Dict, List, Optional, Callable
from pathlib import Path
from datetime import datetime

import config
from moodle import MoodleClient
from handler.solver import (
    extract_text_from_file,
    solve_with_llm,
    generate_solution_docx,
    convert_docx_to_pdf
)

# Setup logging to both console and .txt file
LOG_FILE = config.BASE_DIR / "run_log.txt"
logger = logging.getLogger("vclass_runner")
logger.setLevel(logging.INFO)

# Formatter
formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

# File handler
fh = logging.FileHandler(str(LOG_FILE), encoding="utf-8", mode="a")
fh.setFormatter(formatter)
logger.addHandler(fh)

# Console handler
ch = logging.StreamHandler(sys.stdout)
ch.setFormatter(formatter)
logger.addHandler(ch)

def sanitize_filename(name: str) -> str:
    return "".join(c for c in name if c.isalnum() or c in (" ", "_", "-")).rstrip()

def process_assignment(client: MoodleClient, assign_summary: dict, mode: str = "draft", progress_callback = None):
    act_type = assign_summary.get("type", "assign")
    if act_type == "quiz":
        quiz_id = assign_summary.get("quiz_id")
        title = assign_summary.get("title", f"Quiz {quiz_id}")
        logger.info(f"\n==========================================")
        logger.info(f"Detected Quiz: {title} (ID: {quiz_id})")
        logger.info(f"==========================================")
        detail = client.get_quiz_detail(quiz_id)
        logger.info(f"Quiz info: {detail.get('info')} | Can Attempt: {detail.get('can_attempt')}")
        if mode == "auto":
            from handler.quiz_solver import QuizSolver
            solver = QuizSolver(client, quiz_id=quiz_id, section_resources=assign_summary.get("section_resources"), progress_callback=progress_callback)
            return solver.solve_entire_quiz()
        return detail

    if act_type == "forum":
        forum_id = assign_summary.get("forum_id")
        title = assign_summary.get("title", f"Forum {forum_id}")
        logger.info(f"\n==========================================")
        logger.info(f"Detected Forum: {title} (ID: {forum_id})")
        logger.info(f"==========================================")
        from handler.forum_core import ForumHandler
        handler = ForumHandler(client, forum_id=forum_id, section_resources=assign_summary.get("section_resources"))
        return handler.process_forum(mode=mode, progress_callback=progress_callback)

    assign_id = assign_summary.get("assign_id")
    title = assign_summary["title"]
    course_title = assign_summary.get("course_title", "Mata Kuliah")
    logger.info(f"\n==========================================")
    logger.info(f"Processing Assignment: {title} (ID: {assign_id}) | Course: {course_title}")
    logger.info(f"==========================================")

    # 1. Fetch Details & Submission Status
    detail = client.get_assignment_detail(assign_id, assign_summary.get("section_resources"))
    sub_status = detail.get("submission_status") or "Belum ada ajuan yang dibuat"
    logger.info(f"Status: {sub_status} | Can Submit: {detail.get('can_submit')} | Due: {detail.get('due_date')}")

    if any(k in sub_status.lower() for k in ["submitted", "terkirim"]):
        logger.info("Assignment already submitted. Skipping.")
        return

    if not detail.get("can_submit"):
        logger.warning("Assignment submission form is not open / past cut-off. Skipping.")
        return

    # 2. Ephemeral Temp Directory
    task_temp = config.TEMP_DIR / f"task_{assign_id}"
    task_temp.mkdir(parents=True, exist_ok=True)

    try:
        # 3. Download Question Attachments
        question_text_parts = []
        detail_intro = detail.get("intro_text") or ""
        if detail_intro:
            question_text_parts.append(f"Petunjuk Teks:\n{detail_intro}")

        for l_file in detail["lecturer_files"]:
            local_path = task_temp / l_file["filename"]
            logger.info(f"Downloading lecturer question file: {l_file['filename']}")
            client.download_file(l_file["url"], local_path)
            extracted = extract_text_from_file(local_path)
            if extracted:
                question_text_parts.append(f"Isi Dokumen Soal ({l_file['filename']}):\n{extracted}")

        all_question_text = "\n\n".join(question_text_parts)

        # 4. Download Related Section Resources (Materi)
        material_text_parts = []
        for res in detail.get("section_resources", []):
            logger.info(f"Inspecting lecture resource: {res['title']}")
            r_resp = client.session.get(res["url"])
            from bs4 import BeautifulSoup
            r_soup = BeautifulSoup(r_resp.text, "html.parser")
            res_link = r_soup.find("div", class_="resourceworkaround") or r_soup.find("a", href=lambda h: h and "pluginfile.php" in h)
            if res_link:
                a_tag = res_link.find("a") if res_link.name != "a" else res_link
                if a_tag and a_tag.get("href"):
                    href_str = a_tag["href"]
                    import urllib.parse
                    parsed_path = urllib.parse.urlparse(href_str).path
                    ext = Path(parsed_path).suffix.lower()
                    if not ext or len(ext) > 6:
                        ext = ".pdf"
                    filename = sanitize_filename(res["title"]) + ext
                    local_materi = task_temp / filename
                    try:
                        client.download_file(href_str, local_materi)
                        m_text = extract_text_from_file(local_materi)
                        if m_text:
                            material_text_parts.append(f"Materi ({res['title']}):\n{m_text[:8000]}")
                    except Exception as err:
                        logger.warning(f"Could not download resource {res['title']}: {err}")

        all_material_text = "\n\n".join(material_text_parts)

        # 5. Form & Submission Capabilities
        form_params = client.get_submission_form_params(assign_id)
        if not form_params:
            logger.error("Could not obtain Moodle submission form parameters.")
            return

        accepted_types = form_params.get("accepted_types", [])
        logger.info(f"Moodle Accepted File Types: {accepted_types}")

        # 6. Deteksi Kategori Tugas via Zero-Shot Semantic Intent Classifier:
        # Menentukan apakah tugas ini membutuhkan Colab (.ipynb), Tulis Tangan Binder V3, atau Dokumen Ketik (.docx/.pdf)
        from handler.solver import classify_assignment_delivery_format

        attached_file_names = [f.get("filename", "") for f in detail.get("lecturer_files", [])]
        for r in detail.get("section_resources", []):
            if r.get("title"):
                attached_file_names.append(r.get("title"))

        if progress_callback:
            progress_callback("Menganalisis format pengerjaan tugas (Semantic Classifier)...", "dalam proses")

        delivery_format = classify_assignment_delivery_format(
            course_title=course_title,
            task_title=title,
            instructions=detail.get("intro_text", "") + "\n" + all_question_text,
            attached_files=attached_file_names
        )
        logger.info(f"HASIL KLASIFIKASI DELIVERY FORMAT: '{delivery_format.upper()}' untuk {title}")

        is_colab_praktikum = (delivery_format == "colab")
        is_handwriting_task = (delivery_format == "handwriting")

        base_name = f"{config.STUDENT_NAME}_{config.STUDENT_CLASS}_{sanitize_filename(title)}"

        if is_colab_praktikum:
            logger.info("DETEKSI TUGAS PRAKTIKUM: Mengaktifkan Colab Exporter Engine (Ide 2)...")
            if progress_callback:
                progress_callback("Mengunduh master notebook praktikum...", "dalam proses")
            from handler.colab_exporter import solve_and_export_colab_praktikum

            master_nb = None
            ipynb_candidates = list(task_temp.glob("*.ipynb"))
            if ipynb_candidates:
                master_nb = ipynb_candidates[0]
            else:
                for res in detail.get("section_resources", []):
                    r_url = res.get("url", "")
                    if ".ipynb" in r_url.lower() or "materi" in res.get("title", "").lower() or "praktikum" in res.get("title", "").lower():
                        dl_path = task_temp / "master_praktikum.ipynb"
                        try:
                            client.download_file(r_url, dl_path)
                            if dl_path.exists() and dl_path.stat().st_size > 500:
                                master_nb = dl_path
                                break
                        except Exception as e_nb:
                            logger.warning(f"Gagal download notebook dari {r_url}: {e_nb}")

            if not master_nb:
                # Cek di temp directory
                temp_ipynbs = list(config.TEMP_DIR.glob("*.ipynb"))
                if temp_ipynbs:
                    master_nb = temp_ipynbs[0]

            if not master_nb:
                raise FileNotFoundError("Master notebook (.ipynb) praktikum tidak ditemukan di materi perkuliahan!")

            if progress_callback:
                progress_callback("Sedang membuat colab (menulis code)...", "dalam proses")

            pdf_path = config.OUTPUT_DIR / f"{base_name}.pdf"
            solve_and_export_colab_praktikum(
                master_nb_path=master_nb,
                output_pdf_path=pdf_path,
                assign_title=title
            )
            file_to_upload = pdf_path
            solution_text = f"Laporan Praktikum Colab dieksekusi secara lokal dari {master_nb.name} dan diekspor via Headless Chrome Print (Skia/PDF)."
            logger.info(f"Colab practicum artifact siap: {file_to_upload}")
            if progress_callback:
                progress_callback("Laporan Colab selesai dieksekusi & di-render", "berhasil")

        elif is_handwriting_task:
            logger.info("DETEKSI TUGAS TULIS TANGAN: Mengaktifkan Master Handwriting Engine V3...")
            if progress_callback:
                progress_callback("Menganalisis materi & menyusun jawaban via AI...", "dalam proses")
            solution_text = solve_with_llm(
                assignment_title=title,
                instructions="Jawab tugas matematika/pembuktian berikut dalam format teks poin-poin terstruktur yang siap disalin ke lembar kertas bergaris.",
                question_text=all_question_text,
                material_context=all_material_text
            )

            if progress_callback:
                progress_callback("Sedang merender tulisan tangan di kertas binder asli...", "dalam proses")

            from handler.handwriting_engine_v3 import render_homework_pages
            # Susun plan baris per baris (Halaman 1 ada identitas, Halaman 2+ murni isi)
            lines = [l.strip() for l in solution_text.splitlines() if l.strip()]
            pages_plan = []
            
            p_idx = 1
            line_ptr = 0
            while line_ptr < len(lines):
                page_items = []
                if p_idx == 1:
                    # Halaman 1 ada identitas mahasiswa
                    page_items.extend([
                        (1, 340, f"Nama : {config.STUDENT_NAME}"),
                        (2, 340, f"NPM  : {config.STUDENT_NPM}"),
                        (3, 340, f"Kelas : {config.STUDENT_CLASS}"),
                    ])
                    cur_row = 5
                    max_row = 24
                else:
                    # Halaman lanjutan TANPA identitas, langsung tancap gas dari baris 1
                    cur_row = 1
                    max_row = 24

                while cur_row <= max_row and line_ptr < len(lines):
                    page_items.append((cur_row, 340, lines[line_ptr]))
                    cur_row += 1
                    line_ptr += 1
                
                pages_plan.append(page_items)
                p_idx += 1

            pdf_path = render_homework_pages(pages_plan, output_prefix=base_name)
            file_to_upload = pdf_path
            logger.info(f"Handwriting artifact siap: {file_to_upload}")
            if progress_callback:
                progress_callback("Render tulisan tangan selesai", "berhasil")
        else:
            logger.info("SOLVING STANDARD ASSIGNMENT: Calling LLM Solver...")
            if progress_callback:
                progress_callback("Menganalisis materi & menyusun dokumen via AI...", "dalam proses")
            solution_text = solve_with_llm(
                assignment_title=title,
                instructions=detail.get("intro_text", ""),
                question_text=all_question_text,
                material_context=all_material_text
            )

            docx_path = config.OUTPUT_DIR / f"{base_name}.docx"
            generate_solution_docx(
                output_path=docx_path,
                assignment_title=title,
                solution_text=solution_text
            )

            file_to_upload = docx_path
            if accepted_types and ".pdf" in accepted_types and ".docx" not in accepted_types:
                if progress_callback:
                    progress_callback("Mengonversi dokumen ke format PDF...", "dalam proses")
                pdf_path = config.OUTPUT_DIR / f"{base_name}.pdf"
                convert_docx_to_pdf(docx_path, pdf_path)
                file_to_upload = pdf_path
            elif ".pdf" in accepted_types:
                if progress_callback:
                    progress_callback("Mengonversi dokumen ke format PDF...", "dalam proses")
                pdf_path = config.OUTPUT_DIR / f"{base_name}.pdf"
                convert_docx_to_pdf(docx_path, pdf_path)
                file_to_upload = pdf_path

            logger.info(f"Prepared standard submission artifact: {file_to_upload}")
            if progress_callback:
                progress_callback("Dokumen tugas selesai disusun", "berhasil")

        # 8. Submit or Draft Mode
        if mode == "auto":
            if progress_callback:
                progress_callback("Mengunggah berkas ke area draft V-Class...", "submitting")
            logger.info(f"Auto-submitting to Moodle draft area (draftitemid={form_params['draft_itemid']})...")
            upload_res = client.upload_draft_file(
                draft_itemid=form_params["draft_itemid"],
                file_path=file_to_upload,
                sesskey=form_params["sesskey"],
                author=form_params["author"]
            )
            logger.info(f"Draft upload response: {upload_res}")

            logger.info("Submitting assignment to lecturer...")
            sub_ok = client.submit_assignment(
                assign_id=assign_id,
                sesskey=form_params["sesskey"],
                draft_itemid=form_params["draft_itemid"]
            )
            if sub_ok:
                if progress_callback:
                    progress_callback("Tugas berhasil diserahkan ke V-Class", "berhasil")
                logger.info(f"SUCCESS: Assignment '{title}' successfully submitted to V-Class!")
            else:
                if progress_callback:
                    progress_callback("Gagal submit tugas ke V-Class", "gagal")
                logger.error(f"FAILED: Submission post returned error for '{title}'")
        else:
            if progress_callback:
                progress_callback("Draft dokumen tersimpan.")
            logger.info(f"DRAFT MODE: File saved at {file_to_upload}. No final submission made.")

        # Catat ke laporan konsolidasi harian
        try:
            from laporan_consolidator import append_task_report
            content_block = (
                f"--- PERTANYAAN/SOAL ---\n{all_question_text}\n\n"
                f"--- HASIL PENYELESAIAN JAWABAN (LLM) ---\n{solution_text}"
            )
            append_task_report(
                materi=f"{assign_summary.get('course_title', 'Mata Kuliah')} - {assign_summary.get('section_title', 'Section')}",
                task_title=title,
                task_type="assignment",
                soal_dan_jawaban=content_block,
                notes=f"Mode: {mode.upper()} | File: {file_to_upload.name}"
            )
            logger.info("Berhasil mencatat assignment ke laporan konsolidasi harian (outputs/laporan_pengerjaan_YYYY-MM-DD.txt)")
        except Exception as err_lap:
            logger.warning(f"Gagal mencatat assignment ke laporan konsolidasi harian: {err_lap}")

    finally:
        # Ephemeral storage cleanup
        if task_temp.exists():
            shutil.rmtree(task_temp, ignore_errors=True)
            logger.info("Ephemeral temporary files cleaned up.")

STATUS_CACHE_FILE = config.BASE_DIR / "state" / "task_status_cache.json"

def normalize_moodle_grade(grade_str: str, poin_str: str = "") -> float:
    """
    Normalisasi nilai Moodle ke skala persentase 0.0 - 100.0 secara universal.
    Menangani semua gaya dosen Gunadarma:
    - Skala 100: '80,00 dari 100,00' -> 80.0
    - Skala 10:  '10,00 dari 10,00' -> 100.0
    - Persentase: '(100%)', '91,67%' -> 100.0 / 91.67
    - Rasio Poin: '2,75/3,00' -> (2.75 / 3.0) * 100 = 91.67
    """
    if not grade_str and not poin_str:
        return 0.0

    # 1. Cek pola persentase eksplisit misal '(100%)' atau '91,67%'
    m_pct = re.search(r"(\d+(?:[,\.]\d+)?)\s*%", grade_str)
    if m_pct:
        try:
            return float(m_pct.group(1).replace(",", "."))
        except ValueError:
            pass

    # 2. Cek format 'X dari Y' misal '10,00 dari 10,00' atau '63,64 dari 100,00'
    m_dari = re.search(r"(\d+(?:[,\.]\d+)?)\s*dari\s*(\d+(?:[,\.]\d+)?)", grade_str, re.IGNORECASE)
    if m_dari:
        try:
            obtained = float(m_dari.group(1).replace(",", "."))
            max_val = float(m_dari.group(2).replace(",", "."))
            if max_val > 0:
                return (obtained / max_val) * 100.0
        except ValueError:
            pass

    # 3. Cek format rasio poin 'X / Y' misal '2,75/3,00' atau '7,00/11,00'
    check_str = poin_str if poin_str else grade_str
    m_ratio = re.search(r"(\d+(?:[,\.]\d+)?)\s*/\s*(\d+(?:[,\.]\d+)?)", check_str)
    if m_ratio:
        try:
            obtained = float(m_ratio.group(1).replace(",", "."))
            max_val = float(m_ratio.group(2).replace(",", "."))
            if max_val > 0:
                return (obtained / max_val) * 100.0
        except ValueError:
            pass

    # 4. Fallback angka tunggal
    m_single = re.search(r"(\d+(?:[,\.]\d+)?)", grade_str)
    if m_single:
        try:
            val = float(m_single.group(1).replace(",", "."))
            # Jika dosen memakai skala 10 (misal 8.5)
            if val <= 10.0 and ("10" in grade_str or "10" in poin_str):
                return val * 10.0
            return val
        except ValueError:
            pass

    return 0.0


def get_all_tasks_status(client: MoodleClient, update_cache: bool = True) -> Dict[str, list]:
    """
    Scan seluruh aktivitas (kuis, tugas, forum) di semua kursus mahasiswa.
    Mengembalikan dictionary:
    - completed: daftar tugas yang sudah selesai dikerjakan / terkirim
    - open_tasks: daftar tugas yang saat ini terbuka & bisa dikerjakan
    - locked_tasks: daftar tugas yang belum dibuka / sudah lewat batas
    """
    courses = client.get_enrolled_courses()
    logger.info(f"Total enrolled courses: {len(courses)}")
    completed = []
    open_tasks = []
    locked_tasks = []

    for c in courses:
        activities = client.scan_course_activities(c["id"])
        course_title = c.get("title", "Mata Kuliah")

        for act in activities:
            t = act.get("type")
            title = act.get("title", "")
            act["course_title"] = course_title

            if t == "quiz":
                qid = act.get("quiz_id")
                q_detail = client.get_quiz_detail(qid)
                att = q_detail.get("attempt_summary", {})
                status_att = att.get("Status", "")
                grade = att.get("Nilai", "")
                can_attempt = q_detail.get("can_attempt", False)
                attempts_done = q_detail.get("attempts_done", 0)
                remains = q_detail.get("remaining_attempts")

                # KASUS 1: Masih ada attempt yang bisa dikerjakan (can_attempt == True)
                if can_attempt:
                    act["quiz_detail"] = q_detail
                    act["detail"] = {
                        "due_date": q_detail.get("fields", {}).get("Hari / Tanggal")
                                    or q_detail.get("info", "Kuis Terbuka"),
                        "submission_status": "Quiz Open",
                        "can_submit": True,
                    }

                    # SAFEGUARD UNIVERSAL: Hitung nilai ternormalisasi (0-100%)
                    poin = att.get("Poin", "")
                    normalized_score = normalize_moodle_grade(grade, poin)

                    # Jika kuis sudah pernah dikerjakan dan nilai >= 85%, LOCK SELESAI
                    if attempts_done > 0 and normalized_score >= 85.0:
                        info_str = f"{title} (Nilai: {grade} | {normalized_score:.1f}%)"
                        completed.append({
                            "type": "quiz",
                            "title": title,
                            "course_title": course_title,
                            "info": info_str,
                            "status": "Selesai",
                            "completed_at": att.get("Selesai") or "",
                            "raw": act
                        })
                        continue

                    if attempts_done > 0:
                        rem_str = f"Sisa {remains} attempt" if remains is not None else "Attempt Ulang"
                        score_hint = f" | Nilai: {grade}" if grade else ""
                        info_str = f"{title} ({rem_str}{score_hint})"
                    else:
                        info_str = f"{title} (Bisa Dikerjakan)"

                    open_tasks.append({
                        "type": "quiz",
                        "title": title,
                        "course_title": course_title,
                        "info": info_str,
                        "status": "Terbuka",
                        "raw": act
                    })

                # KASUS 2: Attempt sudah habis / kuis sudah selesai dikerjakan (can_attempt == False dan pernah dikerjakan)
                elif "selesai" in status_att.lower() or attempts_done > 0:
                    info = f"{title}"
                    if grade:
                        info += f" (Nilai: {grade})"
                    completed.append({
                        "type": "quiz",
                        "title": title,
                        "course_title": course_title,
                        "info": info,
                        "status": "No attemps more",
                        "completed_at": att.get("Selesai") or "",
                        "raw": act
                    })

                # KASUS 3: Belum dibuka / lewat batas waktu tanpa dikerjakan
                else:
                    locked_tasks.append({
                        "type": "quiz",
                        "title": title,
                        "course_title": course_title,
                        "status": "Terkunci"
                    })

            elif t == "forum":
                fid = act.get("forum_id")
                if not fid:
                    continue
                f_detail = client.get_forum_detail(fid, act.get("section_resources"))
                act["forum_detail"] = f_detail

                if f_detail.get("already_participated"):
                    completed.append({
                        "type": "forum",
                        "title": title,
                        "course_title": course_title,
                        "info": f"{title} (Telah Ditanggapi)",
                        "status": "Selesai",
                        "raw": act
                    })
                elif f_detail.get("is_cutoff") or f_detail.get("is_all_locked"):
                    locked_tasks.append({
                        "type": "forum",
                        "title": title,
                        "course_title": course_title,
                        "status": "Terkunci (Batas Waktu Berakhir)"
                    })
                elif not f_detail.get("is_announcement") and f_detail.get("is_postable"):
                    act["detail"] = {
                        "due_date": "Forum Diskusi Terbuka",
                        "submission_status": "Forum Open",
                        "can_submit": True,
                    }
                    open_tasks.append({
                        "type": "forum",
                        "title": title,
                        "course_title": course_title,
                        "info": f"{title} (Forum Diskusi)",
                        "status": "Terbuka",
                        "raw": act
                    })
                else:
                    locked_tasks.append({
                        "type": "forum",
                        "title": title,
                        "course_title": course_title,
                        "status": "Terkunci/Pengumuman"
                    })

            else:
                assign_id = act.get("assign_id")
                if not assign_id:
                    continue
                detail = client.get_assignment_detail(assign_id, act.get("section_resources"))
                sub_status = detail.get("submission_status", "")
                if any(k in sub_status.lower() for k in ["submitted", "terkirim"]):
                    completed.append({
                        "type": "assign",
                        "title": title,
                        "course_title": course_title,
                        "info": f"{title} (Terkirim)",
                        "status": "Selesai",
                        "completed_at": detail.get("last_modified") or "",
                        "raw": act
                    })
                elif detail.get("can_submit") and detail["submission_status"] != "Submitted for grading":
                    act["detail"] = detail
                    open_tasks.append({
                        "type": "assign",
                        "title": title,
                        "course_title": course_title,
                        "info": f"{title} (Bisa Dikumpulkan)",
                        "status": "Terbuka",
                        "raw": act
                    })
                else:
                    locked_tasks.append({
                        "type": "assign",
                        "title": title,
                        "course_title": course_title,
                        "status": "Terkunci"
                    })

    result = {
        "completed": completed,
        "open_tasks": open_tasks,
        "locked_tasks": locked_tasks
    }

    if update_cache:
        try:
            STATUS_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
            cache_data = {
                "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "total_completed": len(completed),
                "total_open": len(open_tasks),
                "completed": [x["info"] for x in completed],
                "open": [x["title"] for x in open_tasks]
            }
            STATUS_CACHE_FILE.write_text(json.dumps(cache_data, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            logger.warning(f"Gagal memperbarui status cache: {e}")

    return result

def scan_all_pending(client: MoodleClient):
    status_data = get_all_tasks_status(client, update_cache=True)
    return [x["raw"] for x in status_data["open_tasks"]]

def main():
    parser = argparse.ArgumentParser(description="V-Class Gunadarma Automation Runner")
    parser.add_argument("--scan", action="store_true", help="Scan pending assignments only")
    parser.add_argument("--run", action="store_true", help="Run solver on pending assignments")
    parser.add_argument("--assign", type=str, help="Run on specific assignment ID")
    parser.add_argument("--mode", choices=["auto", "draft"], default="draft", help="Execution mode (auto submit or draft)")
    args = parser.parse_args()

    client = MoodleClient()
    client.login()

    if args.assign:
        summary = {
            "assign_id": args.assign,
            "title": f"Assignment {args.assign}",
            "section_resources": []
        }
        process_assignment(client, summary, mode=args.mode)
        return

    pending = scan_all_pending(client)
    logger.info(f"\n==========================================")
    logger.info(f"FOUND {len(pending)} PENDING ASSIGNMENT(S)")
    logger.info(f"==========================================")
    for p in pending:
        logger.info(f"- [{p['course_title'][:25]}] {p['title']} (Due: {p['detail']['due_date']})")

    if args.run and pending:
        for p in pending:
            process_assignment(client, p, mode=args.mode)

if __name__ == "__main__":
    main()
