import json
from datetime import datetime
from moodle import MoodleClient
import config

def generate_comprehensive_report():
    c = MoodleClient()
    c.login()
    
    # Target courses: 8 (Teori) and 24 (Praktikum)
    target_courses = [
        ("8", "PTA 2026/2027 | 2-FTI | Komputasi Big Data | TEAM TEACHING"),
        ("24", "PTA 2026/2027 | 2-FTI | Praktikum Komputasi Big Data")
    ]
    
    lines = []
    lines.append("=" * 65)
    lines.append("        LAPORAN STATUS V-CLASS UNIVERSITAS GUNADARMA")
    lines.append(f"Waktu Scan : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"Mahasiswa  : {c.user_fullname}")
    lines.append(f"Akun       : {c.username}")
    lines.append(f"Kelas/NPM  : {config.STUDENT_CLASS} / {config.STUDENT_NPM}")
    lines.append("=" * 65)
    lines.append("")
    
    total_activities = 0
    total_quizzes = 0
    total_assignments = 0
    
    for cid, cname in target_courses:
        lines.append(f"\n[KURSUS ID: {cid}] {cname}")
        lines.append("-" * 65)
        
        acts = c.scan_course_activities(cid)
        for act in acts:
            total_activities += 1
            atype = act.get("type")
            title = act.get("title")
            
            if atype == "quiz":
                total_quizzes += 1
                qid = act.get("quiz_id")
                qdetail = c.get_quiz_detail(qid)
                f = qdetail.get("fields", {})
                att = qdetail.get("attempt_summary", {})
                
                status_att = att.get("Status", "Belum Dikerjakan")
                lines.append(f"  * [Kuis] {title} (ID: {qid})")
                lines.append(f"    Section : {act.get('section_title')}")
                lines.append(f"    Jadwal  : {f.get('Hari / Tanggal', '-')} | Pukul: {f.get('Pukul', '-')}")
                lines.append(f"    Aturan  : {f.get('Durasi', '-')} | {f.get('Jenis Soal', '-')} | {f.get('Kesempatan menjawab', '-')}")
                lines.append(f"    Status  : {status_att} (Can Attempt: {qdetail.get('can_attempt')})")
                lines.append("")
                
            elif atype == "assign":
                total_assignments += 1
                aid = act.get("assign_id")
                adetail = c.get_assignment_detail(aid, act.get("section_resources"))
                
                lines.append(f"  * [Tugas] {title} (ID: {aid})")
                lines.append(f"    Section : {act.get('section_title')}")
                lines.append(f"    Deadline: {adetail.get('due_date')}")
                lines.append(f"    Status  : {adetail.get('submission_status')}")
                if adetail.get("lecturer_files"):
                    for lf in adetail["lecturer_files"]:
                        lines.append(f"    Lampiran Soal: {lf['filename']}")
                lines.append("")
                
    lines.append("=" * 65)
    lines.append("RINGKASAN AKHIR:")
    lines.append(f"- Total Kursus Terpantau : {len(target_courses)}")
    lines.append(f"- Total Kuis (Quiz)      : {total_quizzes}")
    lines.append(f"- Total Penugasan (Assign: {total_assignments}")
    lines.append("=" * 65)
    
    out_path = config.BASE_DIR / "laporan_scan_vclass.txt"
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Report written to: {out_path}")

if __name__ == "__main__":
    generate_comprehensive_report()
