"""
Sandbox & Verification Suite for V-Class Forum Autonomous Engine
-----------------------------------------------------------------
Memverifikasi:
1. Penolakan terhadap forum yang tidak memiliki pertanyaan/instruksi dosen (isi cuma '.', whitespace, atau simbol).
2. Deteksi bahwa mahasiswa sudah berpartisipasi (anti-duplikasi, perbaikan bug aut != user_name).
3. Deteksi batas waktu berakhir (cutoff alert) & thread terkunci.
4. Uji live langsung pada Forum M6 (ID: 16301) di portal V-Class.
"""

import os
import sys
from pathlib import Path
from bs4 import BeautifulSoup
from unittest.mock import MagicMock

# Pastikan path repo vclass-automation terdaftar
PROJECT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_DIR))
os.chdir(str(PROJECT_DIR))

import config
from moodle import MoodleClient
from forum_handler import ForumHandler


def run_unit_sandbox_tests():
    print("=" * 65)
    print("RUNNING UNIT SANDBOX TESTS (OFFLINE MOCKS)")
    print("=" * 65)

    # 1. Test clean_prompt_text & is_valid_instruction
    invalid_prompts = [
        "",
        "   ",
        ".",
        "..",
        "...",
        "-",
        "--",
        ". Tautan permanen",
        "Tautan permanen Tampilkan induk",
        "None",
        "tes"
    ]

    for p in invalid_prompts:
        assert not ForumHandler.is_valid_instruction(p), f"GAGAL: Prompt filler '{p}' seharusnya ditolak!"
    print("[PASS] Validasi Prompt: Semua filler/titik/simbol berhasil ditolak.")

    valid_prompts = [
        "Jelaskan perbedaan linked list dan array dari sisi alokasi memori?",
        "Silakan berikan tanggapan mengenai implementasi SATUSEHAT di fasyankes daerah.",
        "Buatlah rangkuman materi tentang dasar hukum SIKNAS minimal 200 kata."
    ]

    for p in valid_prompts:
        assert ForumHandler.is_valid_instruction(p), f"GAGAL: Prompt valid '{p}' seharusnya diterima!"
    print("[PASS] Validasi Prompt: Semua instruksi akademik valid berhasil diterima.")

    # 2. Test Empty Lecturer Post Rejection in process_forum (Mocking HTML)
    mock_client = MagicMock()
    mock_client.user_fullname = "RAJA AZKA OKTABRIANO 51425061"
    mock_client.base_url = "https://v-class.gunadarma.ac.id"

    # Detail forum dengan intro kosong
    mock_client.get_forum_detail.return_value = {
        "forum_id": "99999",
        "title": "Forum Uji Coba Kosong",
        "intro_text": "",
        "discussions": [{"id": "111", "title": "Topik Kosong", "url": "https://v-class.gunadarma.ac.id/mod/forum/discuss.php?d=111"}],
        "can_post": False,
        "is_postable": True,
        "is_announcement": False,
        "already_participated": False,
        "is_cutoff": False,
        "is_all_locked": False,
    }

    # Thread HTML dimana dosen cuma posting titik '.'
    html_thread_dot = """
    <html>
      <article class="forum-post-container" id="p1">
        <div class="forumpost">
          <header><a href="user/view.php?id=500">Dosen Pengampu</a></header>
          <div class="post-content-container"><p>.</p></div>
          <a href="post.php?reply=1">Balas</a>
        </div>
      </article>
    </html>
    """
    mock_resp = MagicMock()
    mock_resp.text = html_thread_dot
    mock_client.session.get.return_value = mock_resp

    handler = ForumHandler(mock_client, forum_id="99999")
    # Pasang spy pada _call_llm agar memastikan LLM TIDAK PERNAH dipanggil
    handler._call_llm = MagicMock(side_effect=AssertionError("LLM TIDAK BOLEH DIPANGGIL JIKA INSTRUKSI KOSONG!"))

    res = handler.process_forum(mode="auto")
    assert res["status"] == "empty_lecturer_prompt", f"GAGAL: Status seharusnya empty_lecturer_prompt, didapat: {res}"
    print(f"[PASS] Quality Gate Forum: Dosen posting '.' berhasil ditolak seketika -> {res['status']}")

    # 3. Test Fallback ke Intro bila Post Dosen Kosong tapi Intro Berisi
    mock_client.get_forum_detail.return_value["intro_text"] = "Diskusikan studi kasus implementasi linked list vs array."
    # Pasang mock _call_llm untuk mengembalikan teks agar memvalidasi alur lolos
    handler._call_llm = MagicMock(return_value="Tanggapan akademik mahasiswa.")
    res_intro = handler.process_forum(mode="draft")
    assert res_intro["status"] == "draft_saved"
    print(f"[PASS] Quality Gate Forum: Intro forum berhasil digunakan saat post dosen kosong -> {res_intro['status']}")

    print("\nSeluruh pengujian unit sandbox offline BERHASIL 100%!\n")


def run_live_forum_sandbox():
    print("=" * 65)
    print("RUNNING LIVE SANDBOX TEST ON FORUM M6 (ID: 16301)")
    print("=" * 65)

    client = MoodleClient()
    client.login()

    print("\n1. Menguji get_forum_detail('16301')...")
    detail = client.get_forum_detail("16301")
    print(f"   - Title                : {detail.get('title')}")
    print(f"   - Intro Text           : {repr(detail.get('intro_text'))}")
    print(f"   - Is Cutoff Alert      : {detail.get('is_cutoff')}")
    print(f"   - Already Participated : {detail.get('already_participated')}")
    print(f"   - Is Postable          : {detail.get('is_postable')}")
    print(f"   - Total Discussions    : {len(detail.get('discussions', []))}")

    assert detail.get("is_cutoff") is True, "GAGAL: Alert batas waktu forum seharusnya terdeteksi True!"
    assert detail.get("already_participated") is True, "GAGAL: Partisipasi Raja Azka seharusnya terdeteksi True!"
    assert detail.get("is_postable") is False, "GAGAL: Forum expired seharusnya is_postable = False!"
    print("   -> [PASS] Metadata Forum M6 terverifikasi: Expired + Already Participated.")

    print("\n2. Menguji eksekusi ForumHandler('16301').process_forum()...")
    handler = ForumHandler(client, forum_id="16301")
    # Cegah pemanggilan LLM
    handler._call_llm = MagicMock(side_effect=AssertionError("LLM terpanggil pada forum yang seharusnya ditolak!"))

    res = handler.process_forum(mode="auto")
    print(f"   - Status Hasil         : {res.get('status')}")
    print(f"   - Message              : {res.get('message')}")

    assert res.get("status") in ["already_submitted", "locked_or_expired", "empty_lecturer_prompt"], \
        f"GAGAL: Forum M6 seharusnya tidak dieksekusi! Hasil: {res}"
    print(f"   -> [PASS] Eksekusi dihentikan dengan aman: {res.get('status')}")

    print("\n3. Menguji Task Categorization di runner.py...")
    from runner import get_all_tasks_status
    status_summary = get_all_tasks_status(client, update_cache=True)
    open_titles = [t["title"] for t in status_summary["open_tasks"]]
    completed_titles = [t["title"] for t in status_summary["completed"]]

    print(f"   - Total Tugas Terbuka  : {len(status_summary['open_tasks'])}")
    print(f"   - Open Titles          : {open_titles}")

    assert "Forum M6" not in open_titles, "GAGAL: Forum M6 masih nyasar di open_tasks!"
    assert "Forum Hak Merek" not in open_titles, "GAGAL: Forum Hak Merek masih nyasar di open_tasks!"
    assert "Forum Linked List" not in open_titles, "GAGAL: Forum Linked List masih nyasar di open_tasks!"
    print("   -> [PASS] SEMUA forum lama (M6, Hak Merek, Linked List) bersih dari open_tasks!")
    print(f"   -> Status Cache berhasil diperbarui di state/task_status_cache.json.")

    print("\n" + "=" * 65)
    print("SEMUA SANDBOX TEST (UNIT + LIVE LMS) LOLOS SEMPURNA!")
    print("=" * 65)


if __name__ == "__main__":
    run_unit_sandbox_tests()
    run_live_forum_sandbox()
