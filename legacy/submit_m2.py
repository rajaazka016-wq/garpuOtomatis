import sys
from pathlib import Path
import config
from moodle import MoodleClient

def main():
    pdf_path = config.OUTPUT_DIR / "51425061_RAJA_AZKA_OKTABRIANO_1IA14_Pertemuan2.pdf"
    if not pdf_path.exists():
        print(f"Error: PDF artifact not found at {pdf_path}")
        sys.exit(1)

    print("Logging in to V-Class...")
    client = MoodleClient()
    client.login()
    print(f"Authenticated as: {client.user_fullname}")

    assign_id = "210"
    print(f"Fetching submission parameters for Assign ID {assign_id}...")
    params = client.get_submission_form_params(assign_id)
    if not params:
        print("Failed to get submission form params.")
        sys.exit(1)

    print(f"Uploading {pdf_path.name} ({pdf_path.stat().st_size} bytes)...")
    upload_res = client.upload_draft_file(
        draft_itemid=params["draft_itemid"],
        file_path=pdf_path,
        sesskey=params["sesskey"],
        author=params["author"]
    )
    print("Draft upload response:", upload_res)

    print("Submitting assignment to V-Class...")
    ok = client.submit_assignment(
        assign_id=assign_id,
        sesskey=params["sesskey"],
        draft_itemid=params["draft_itemid"]
    )

    if ok:
        print("SUCCESS: Tugas M2 (Assign ID 210) berhasil disubmit ke V-Class!")
    else:
        print("FAILED: Submit assignment returned error.")

if __name__ == "__main__":
    main()
