"""Zero-LLM Assignment Handler (mod/assign) for Antigravity Bridge."""

from pathlib import Path
from typing import Any, Dict, Optional

import config
from handler.runner import sanitize_filename
from handler.solver import (
    extract_text_from_file,
    generate_solution_docx,
    convert_docx_to_pdf,
    classify_assignment_delivery_format,
)
from laporan_consolidator import append_task_report
from handler.common import (
    create_logged_in_client,
    find_section_resources,
    load_and_save_materials,
)


def assign_inspect(assign_id: str) -> Dict[str, Any]:
    """Ambil detail tugas, lampiran soal, materi section, dan tipe file yang diterima Moodle."""
    client = create_logged_in_client()
    resources = find_section_resources(client, str(assign_id))
    detail = client.get_assignment_detail(str(assign_id), resources)

    task_temp = config.TEMP_DIR / f"task_{assign_id}"
    task_temp.mkdir(parents=True, exist_ok=True)

    question_parts = []
    if detail.get("intro_text"):
        question_parts.append(f"Petunjuk Teks:\n{detail['intro_text']}")

    downloaded_files = []
    for l_file in detail.get("lecturer_files", []):
        local_path = task_temp / l_file["filename"]
        client.download_file(l_file["url"], local_path)
        downloaded_files.append(str(local_path))
        extracted = extract_text_from_file(local_path)
        if extracted:
            question_parts.append(f"Isi Dokumen Soal ({l_file['filename']}):\n{extracted}")

    material_text, _ = load_and_save_materials(client, str(assign_id), resources)

    context_file = config.TEMP_DIR / f"assign_{assign_id}_context.txt"
    full_ctx = "\n\n".join(question_parts) + "\n\n=== MATERI SECTION ===\n" + material_text
    context_file.write_text(full_ctx, encoding="utf-8")

    form_params = client.get_submission_form_params(str(assign_id)) if detail.get("can_submit") else None
    attached_names = [f.get("filename", "") for f in detail.get("lecturer_files", [])] + [
        r.get("title", "") for r in resources
    ]
    suggested_format = classify_assignment_delivery_format(
        course_title=detail.get("course_title", ""),
        task_title=detail.get("title", ""),
        instructions="\n".join(question_parts),
        attached_files=attached_names,
    )

    return {
        "ok": True,
        "assign_id": str(assign_id),
        "detail": detail,
        "suggested_format": suggested_format,
        "accepted_types": form_params.get("accepted_types", []) if form_params else [],
        "downloaded_files": downloaded_files,
        "context_file": str(context_file),
        "question_preview": "\n\n".join(question_parts)[:3000],
    }


def assign_submit(
    assign_id: str,
    delivery_format: str,
    content: str = "",
    title: Optional[str] = None,
    notebook_path: Optional[str] = None,
    mode: str = "auto",
) -> Dict[str, Any]:
    """
    Render artefak tugas dari konten AGY ('docx', 'pdf', 'handwriting', atau 'colab')
    lalu upload & submit ke V-Class jika mode == 'auto'.
    """
    client = create_logged_in_client()
    detail = client.get_assignment_detail(str(assign_id))
    task_title = title or detail.get("title", f"Tugas_{assign_id}")
    base_name = f"{config.STUDENT_NAME}_{config.STUDENT_CLASS}_{sanitize_filename(task_title)}"

    fmt = delivery_format.lower().strip()
    if fmt == "handwriting":
        from handler.handwriting_engine_v3 import render_homework_pages

        lines = [l.strip() for l in content.splitlines() if l.strip()]
        pages_plan = []
        p_idx = 1
        line_ptr = 0
        while line_ptr < len(lines):
            page_items = []
            if p_idx == 1:
                page_items.extend([
                    (1, 340, f"Nama : {config.STUDENT_NAME}"),
                    (2, 340, f"NPM  : {config.STUDENT_NPM}"),
                    (3, 340, f"Kelas : {config.STUDENT_CLASS}"),
                ])
                cur_row = 5
            else:
                cur_row = 1
            while cur_row <= 21 and line_ptr < len(lines):
                page_items.append((cur_row, 340, lines[line_ptr]))
                cur_row += 1
                line_ptr += 1
            pages_plan.append(page_items)
            p_idx += 1

        pdf_path, _ = render_homework_pages(pages_plan, output_prefix=base_name)
        file_to_upload = Path(pdf_path)

    elif fmt == "colab":
        if not notebook_path or not Path(notebook_path).exists():
            raise FileNotFoundError("notebook_path wajib diisi dan harus ada untuk format colab.")
        from handler.colab_exporter import export_colab_pdf

        pdf_path = config.OUTPUT_DIR / f"{base_name}.pdf"
        export_colab_pdf(Path(notebook_path), pdf_path)
        file_to_upload = pdf_path

    elif fmt in ("docx", "pdf"):
        docx_path = config.OUTPUT_DIR / f"{base_name}.docx"
        generate_solution_docx(
            output_path=docx_path,
            assignment_title=task_title,
            solution_text=content,
        )
        file_to_upload = docx_path
        if fmt == "pdf":
            pdf_path = config.OUTPUT_DIR / f"{base_name}.pdf"
            convert_docx_to_pdf(docx_path, pdf_path)
            file_to_upload = pdf_path
    else:
        raise ValueError(f"delivery_format tidak dikenal: {delivery_format}")

    submitted = False
    if mode == "auto":
        form_params = client.get_submission_form_params(str(assign_id))
        if not form_params:
            raise RuntimeError("Gagal mengambil parameter form submission Moodle.")
        client.upload_draft_file(
            draft_itemid=form_params["draft_itemid"],
            file_path=file_to_upload,
            sesskey=form_params["sesskey"],
            author=form_params["author"],
        )
        submitted = client.submit_assignment(
            assign_id=str(assign_id),
            sesskey=form_params["sesskey"],
            draft_itemid=form_params["draft_itemid"],
        )
        append_task_report(
            materi=task_title,
            task_title=f"Assignment ID {assign_id}",
            task_type="assign",
            soal_dan_jawaban=content[:4000] if content else str(file_to_upload),
            notes=f"Solved via AGY Bridge ({fmt}) | File: {file_to_upload.name} | Submitted: {submitted}",
        )

    return {
        "ok": True,
        "assign_id": str(assign_id),
        "delivery_format": fmt,
        "artifact_path": str(file_to_upload),
        "submitted": submitted,
        "mode": mode,
    }
