import os
import sqlite3
import shutil
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE_DIR = Path(__file__).resolve().parent

def get_firefox_cookies():
    appdata = os.environ.get("APPDATA")
    hai_path = Path(appdata) / "Mozilla" / "Firefox" / "Profiles" / "h6vk4kfp.hai"
    db_path = hai_path / "cookies.sqlite"
    
    tmp_db = BASE_DIR / "temp_cookies.sqlite"
    shutil.copyfile(str(db_path), str(tmp_db))
    
    con = sqlite3.connect(str(tmp_db))
    cur = con.cursor()
    cur.execute("SELECT host, name, value, path, isSecure, expiry FROM moz_cookies WHERE host LIKE '%google%' OR host LIKE '%colab%'")
    rows = cur.fetchall()
    con.close()
    if tmp_db.exists():
        tmp_db.unlink()
        
    cookies = []
    for host, name, value, path, is_sec, exp in rows:
        c = {
            "name": name,
            "value": value,
            "domain": host,
            "path": path,
            "secure": bool(is_sec)
        }
        if exp:
            exp_int = int(exp)
            if exp_int > 10000000000:
                c["expires"] = int(exp_int / 1000)
            elif exp_int > 0:
                c["expires"] = exp_int
            else:
                c["expires"] = -1
        else:
            c["expires"] = -1
        cookies.append(c)
    return cookies

def run_spike():
    cookies = get_firefox_cookies()
    print(f"[1] Loaded {len(cookies)} cookies from Firefox profile 'hai'")
    
    chrome_exe = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=chrome_exe,
            headless=True
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36",
            viewport={"width": 1366, "height": 768}
        )
        context.add_cookies(cookies)
        
        # Test: Open new notebook directly with domcontentloaded
        print("[2] Opening Colab new notebook (#create=true)...")
        page = context.new_page()
        page.goto("https://colab.research.google.com/#create=true", wait_until="domcontentloaded", timeout=30000)
        print("    Landed Title:", page.title())
        
        # Wait a few seconds for Colab UI to initialize
        page.wait_for_timeout(8000)
        print("    Current URL after wait:", page.url)
        print("    Current Title after wait:", page.title())
        
        screenshot_nb = BASE_DIR / "colab_created.png"
        page.screenshot(path=str(screenshot_nb))
        print("    Saved screenshot:", screenshot_nb)
        
        # PrintToPDF
        pdf_path = BASE_DIR / "colab_direct_print.pdf"
        print("[3] Printing to PDF via page.pdf()...")
        page.pdf(
            path=str(pdf_path),
            format="A4",
            print_background=True,
            display_header_footer=True
        )
        print("    PDF created:", pdf_path.exists(), f"Size: {pdf_path.stat().st_size if pdf_path.exists() else 0} bytes")
        
        browser.close()

if __name__ == "__main__":
    run_spike()
