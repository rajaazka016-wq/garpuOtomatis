import os, sqlite3, shutil, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent
APP = Path(os.environ.get("APPDATA")) / "Mozilla" / "Firefox" / "Profiles" / "h6vk4kfp.hai"
TMPDB = BASE / "_c.sqlite"
shutil.copyfile(str(APP / "cookies.sqlite"), str(TMPDB))
con = sqlite3.connect(str(TMPDB)); cur = con.cursor()
cur.execute("SELECT host,name,value,path,isSecure,expiry FROM moz_cookies WHERE host LIKE '%google%' OR host LIKE '%colab%'")
rows = cur.fetchall(); con.close(); TMPDB.unlink(missing_ok=True)
cookies=[]
for h,n,v,pa,sec,exp in rows:
    d={"name":n,"value":v,"domain":h,"path":pa,"secure":bool(sec)}
    if exp:
        e=int(exp); d["expires"]=int(e/1000) if e>10000000000 else e
    else: d["expires"]=-1
    cookies.append(d)
print(f"cookies={len(cookies)}", flush=True)

# Build minimal Pertemuan2 notebook locally for upload (executed later in Colab)
import nbformat as nbf
nb=nbf.v4.new_notebook()
nb.metadata={"kernelspec":{"display_name":"Python 3","name":"python3"},"language_info":{"name":"python"}}
nb.cells=[
 nbf.v4.new_markdown_cell("# Praktikum Komputasi Big Data (Tingkat 2)\n## Pertemuan II - Cement Manufacturing"),
 nbf.v4.new_code_cell("import pandas as pd, numpy as np, seaborn as sns, matplotlib.pyplot as plt\nfrom scipy import stats\nimport warnings; warnings.filterwarnings('ignore')\nplt.style.use('ggplot')\nprint('libs ok')"),
 nbf.v4.new_code_cell("data = pd.read_csv('https://raw.githubusercontent.com/supasonicx/ATA-praktikum-01/main/concrete.csv')\nprint(data.shape)\nprint(data['strength'].mean())\nprint(data.isnull().sum().sum())"),
 nbf.v4.new_code_cell("plt.figure(figsize=(8,5))\nsns.histplot(data['strength'], kde=True)\nplt.title('Histogram Kolom strength')\nplt.show()"),
 nbf.v4.new_code_cell("plt.figure(figsize=(7,4))\nsns.boxplot(x=data['strength'])\nplt.title('Boxplot Kolom Strength')\nplt.show()"),
 nbf.v4.new_code_cell("print(data.describe().to_string())"),
 nbf.v4.new_code_cell("plt.figure(figsize=(7,5))\nsns.scatterplot(x='age', y='strength', data=data)\nplt.title('Hubungan Age vs Strength')\nplt.show()"),
 nbf.v4.new_code_cell("plt.figure(figsize=(10,8))\nsns.heatmap(data.corr(), annot=True, cmap='coolwarm', fmt='.2f')\nplt.title('Heatmap Matriks Korelasi')\nplt.show()"),
 nbf.v4.new_code_cell("print('Cov age:', data['strength'].cov(data['age']))\nprint('Cov cement:', data['strength'].cov(data['cement']))\nprint('Pearson cement-age:', data['cement'].corr(data['age'], method='pearson'))\nprint('Spearman age-strength:', data['age'].corr(data['strength'], method='spearman'))\nstat,pv=stats.pearsonr(data['age'], data['strength'])\nprint('stat:',stat,'p:',pv)"),
]
ipynb_path = BASE / "spike_upload.ipynb"
with open(ipynb_path,"w",encoding="utf-8") as f: nbf.write(nb,f)
print(f"ipynb saved {ipynb_path.stat().st_size}", flush=True)

CHROME=r"C:\Program Files\Google\Chrome\Application\chrome.exe"
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=CHROME, headless=True, args=["--disable-gpu","--no-sandbox"])
    ctx=b.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36", viewport={"width":1366,"height":900}, accept_downloads=True)
    ctx.add_cookies(cookies)
    pg=ctx.new_page()
    print("goto colab", flush=True)
    pg.goto("https://colab.research.google.com/#create=true", wait_until="domcontentloaded", timeout=30000)
    pg.wait_for_timeout(9000)
    print("title:", pg.title(), "url:", pg.url, flush=True)
    # Open dialog via Ctrl+O
    print("press Ctrl+O", flush=True)
    pg.keyboard.press("Control+o")
    pg.wait_for_timeout(3000)

    # In modern Colab, "Upload" is an item in the left pane of the modal
    # Use exact role/text locator that is visible in modal
    print("Click Upload in modal left pane...", flush=True)
    try:
        # Click the Upload row specifically inside the modal
        upload_btn = pg.locator("md-list-item:has-text('Upload'), div.dialog-tab:has-text('Upload'), [aria-label='Upload'], li:has-text('Upload')").first
        upload_btn.click(timeout=5000)
        pg.wait_for_timeout(2000)
    except Exception as e:
        print("modal upload click:", e, flush=True)
        # fallback: click text inside the modal dialog
        pg.locator("text=Upload").last.click(timeout=5000)
        pg.wait_for_timeout(2000)

    pg.screenshot(path=str(BASE/"step_upload_tab.png"))
    fi = pg.locator("input[type=file]")
    print("file inputs:", fi.count(), flush=True)

    if fi.count() > 0:
        print("setting input files (this triggers upload & reload)...", flush=True)
        # Uploading triggers page navigation or editor reload to the new notebook
        with pg.expect_navigation(timeout=30000):
            fi.first.set_input_files(str(ipynb_path))
        pg.wait_for_timeout(8000)
        print("AFTER upload url:", pg.url, "title:", pg.title(), flush=True)
        pg.screenshot(path=str(BASE/"step_after_upload.png"))
    # Connect to runtime first, then Run all
    print("Connecting to runtime...", flush=True)
    connect_btn = pg.locator("colab-connect-button, md-text-button:has-text('Connect'), button:has-text('Connect')").first
    if connect_btn.count() > 0:
        connect_btn.click()
        print("Clicked connect button, waiting for VM allocation...", flush=True)
        pg.wait_for_timeout(10000)
    else:
        print("Connect button not found, pressing Ctrl+F9 directly...", flush=True)

    # Run all via Ctrl+F9
    print("Run all Ctrl+F9", flush=True)
    pg.keyboard.press("Control+F9")
    pg.wait_for_timeout(3000)

    # Handle possible warning dialog "Run anyway" (Colab warns on notebooks not authored by Google)
    try:
        run_anyway = pg.locator("mwc-button:has-text('Run anyway'), button:has-text('Run anyway'), md-filled-button:has-text('Run anyway')").first
        if run_anyway.count() > 0:
            print("Warning dialog detected! Clicking 'Run anyway'...", flush=True)
            run_anyway.click()
            pg.wait_for_timeout(3000)
    except Exception as e:
        print("No run anyway dialog:", e, flush=True)
    # poll for outputs: wait for heatmap/cov text up to 180s
    ok=False
    for i in range(36):
        pg.wait_for_timeout(5000)
        try:
            t = pg.locator("body").inner_text(timeout=5000)
            if "Cov age:" in t and "Spearman" in t:
                print(f"outputs detected at {(i+1)*5}s", flush=True)
                ok=True
                break
        except Exception as e:
            print("poll err", e, flush=True)
        if i%4==3: print(f"waiting... {(i+1)*5}s", flush=True)
    print("outputs_ok:", ok, flush=True)
    pg.screenshot(path=str(BASE/"step_executed.png"))
    pdf = BASE / "spike_Pertemuan2_colab.pdf"
    print("printing pdf...", flush=True)
    pg.pdf(path=str(pdf), format="A4", print_background=True, display_header_footer=True)
    print(f"pdf exists={pdf.exists()} size={pdf.stat().st_size if pdf.exists() else 0}", flush=True)
    b.close()
print("DONE", flush=True)
