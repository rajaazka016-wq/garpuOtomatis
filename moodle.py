import re
import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup
import config

logger = logging.getLogger("vclass_moodle")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

class MoodleClient:
    def __init__(self, base_url: str = config.VCLASS_BASE_URL, 
                 username: str = config.VCLASS_USERNAME, 
                 password: str = config.VCLASS_PASSWORD):
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
        self.logged_in = False
        self.user_fullname = ""

    def probe_login(self) -> Dict:
        """Check if login endpoint is reachable and return HTTP diagnostics."""
        login_url = f"{self.base_url}/login/index.php"
        try:
            resp = self.session.get(login_url, timeout=10)
            return {
                "status_code": resp.status_code,
                "reason": resp.reason,
                "server": resp.headers.get("Server", "Unknown"),
                "has_token": 'name="logintoken"' in resp.text
            }
        except requests.exceptions.RequestException as e:
            return {
                "status_code": 0,
                "reason": str(e),
                "server": "None",
                "has_token": False
            }

    def _login_microsoft(self, ms_oauth_url: str) -> bool:
        """Authenticate via Microsoft 365 Entra ID OAuth2 SSO."""
        logger.info("Initiating automated Microsoft 365 SSO login...")
        r_ms = self.session.get(ms_oauth_url)
        match = re.search(r"\$Config\s*=\s*({.*?});", r_ms.text)
        if not match:
            raise ValueError("Microsoft OAuth Config not found.")
        cfg = json.loads(match.group(1))

        post_url = urljoin(r_ms.url, cfg.get("urlPost", "/login"))
        flow_token = cfg.get("sFT")

        payload = {
            "i13": "0",
            "login": self.username,
            "loginfmt": self.username,
            "type": "11",
            "LoginOptions": "3",
            "lrt": "",
            "lrtPartition": "",
            "hisRegion": "",
            "hisScaleUnit": "",
            "passwd": self.password,
            "ps": "2",
            "psRNGCDefaultType": "",
            "psRNGCEntropy": "",
            "psRNGCSLK": "",
            "canary": cfg.get("canary", ""),
            "ctx": cfg.get("sCtx", ""),
            "hpgrequestid": "",
            "flowToken": flow_token,
            "PPSX": "Pass",
            "NewUser": "1",
            "FoundMSAs": "",
            "fspost": "0",
            "i21": "0",
            "CookieDisclosure": "0",
            "IsFidoSupported": "1",
            "isSignup": "",
            "isSharedDevice": "",
            "isExternalFederation": "",
            "isSilentFederation": ""
        }

        r_post = self.session.post(post_url, data=payload)
        match_post = re.search(r"\$Config\s*=\s*({.*?});", r_post.text)
        if not match_post:
            raise ValueError("Microsoft Login POST response parsing failed.")
        cfg_post = json.loads(match_post.group(1))

        err = cfg_post.get("sErrorMessage") or cfg_post.get("sErrTxt")
        if err and cfg_post.get("stsErrorCode") != 50140:
            raise PermissionError(f"Microsoft authentication failed: {err}")

        # Post KMSI (Keep Me Signed In)
        kmsi_url = urljoin(r_post.url, cfg_post.get("urlPost", "/kmsi"))
        kmsi_payload = {
            "LoginOptions": "3",
            "type": "28",
            "ctx": cfg_post.get("sCtx", ""),
            "hpgrequestid": "",
            "flowToken": cfg_post.get("sFT", ""),
            "canary": cfg_post.get("canary", ""),
            "i21": "0",
            "CookieDisclosure": "0",
            "IsFidoSupported": "1",
            "isSignup": ""
        }
        r_kmsi = self.session.post(kmsi_url, data=kmsi_payload)

        # Retrieve user fullname from profile page
        r_prof = self.session.get(f"{self.base_url}/user/profile.php")
        soup_prof = BeautifulSoup(r_prof.text, "html.parser")
        header_headings = soup_prof.find("div", class_="page-header-headings")
        if header_headings:
            self.user_fullname = header_headings.get_text().strip()
        elif soup_prof.find("h1"):
            self.user_fullname = soup_prof.find("h1").get_text().strip()

        if not self.user_fullname:
            r_my = self.session.get(f"{self.base_url}/my/")
            soup_my = BeautifulSoup(r_my.text, "html.parser")
            user_span = soup_my.find("span", class_="usertext")
            if user_span:
                self.user_fullname = user_span.get_text().strip()

        self.logged_in = True
        logger.info(f"Authenticated successfully via Microsoft SSO as: {self.user_fullname or self.username}")
        return True

    def login(self) -> bool:
        # Re-initialize clean session to ensure no stale cookies interfere with Microsoft OAuth
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
        self.logged_in = False

        login_url = f"{self.base_url}/login/index.php"
        resp = self.session.get(login_url)

        # Check if Microsoft OAuth2 SSO button is present
        soup = BeautifulSoup(resp.text, "html.parser")
        ms_link = soup.find("a", href=lambda h: h and "oauth2/login.php?id=2" in h)
        if ms_link:
            return self._login_microsoft(ms_link["href"])

        # Fallback to standard Moodle direct credentials form
        token_match = re.search(r'name="logintoken" value="([^"]+)"', resp.text)
        if not token_match:
            raise ValueError("CSRF logintoken not found on login page.")

        payload = {
            "anchor": "",
            "logintoken": token_match.group(1),
            "username": self.username,
            "password": self.password
        }
        post_resp = self.session.post(login_url, data=payload)
        if "loginerrormessage" in post_resp.text or "login/index.php" in post_resp.url:
            raise PermissionError("Failed to authenticate to V-Class.")

        soup = BeautifulSoup(post_resp.text, "html.parser")
        user_span = soup.find("span", class_="usertext")
        if user_span:
            self.user_fullname = user_span.get_text().strip()

        self.logged_in = True
        logger.info(f"Authenticated successfully as: {self.user_fullname or self.username}")
        return True

    def get_enrolled_courses(self) -> List[Dict[str, str]]:
        if not self.logged_in:
            self.login()

        resp = self.session.get(f"{self.base_url}/my/")
        
        courses_map = {}

        # Method 1: AJAX Timeline Web Service
        sesskey_m = re.search(r'"sesskey":"([^"]+)"', resp.text)
        if sesskey_m:
            sesskey = sesskey_m.group(1)
            service_url = f"{self.base_url}/lib/ajax/service.php?sesskey={sesskey}&info=core_course_get_enrolled_courses_by_timeline_classification"
            service_payload = [{
                "index": 0,
                "methodname": "core_course_get_enrolled_courses_by_timeline_classification",
                "args": {
                    "offset": 0,
                    "limit": 0,
                    "classification": "all",
                    "sort": "fullname"
                }
            }]
            try:
                res = self.session.post(service_url, json=service_payload, timeout=10)
                data = res.json()
                if isinstance(data, list) and len(data) > 0 and not data[0].get("error"):
                    ajax_courses = data[0]["data"].get("courses", [])
                    for c in ajax_courses:
                        cid = str(c.get("id"))
                        cname = c.get("fullname", f"Course {cid}")
                        courses_map[cid] = {
                            "id": cid,
                            "title": cname,
                            "url": f"{self.base_url}/course/view.php?id={cid}"
                        }
            except Exception as e:
                logger.warning(f"AJAX course fetching fallback: {e}")

        # Method 2: Cross-check dengan User Profile (/user/profile.php) - Menemukan hidden courses (misal Praktikum ID: 24)
        try:
            p_resp = self.session.get(f"{self.base_url}/user/profile.php", timeout=10)
            p_soup = BeautifulSoup(p_resp.text, "html.parser")
            for a in p_soup.find_all("a", href=True):
                if "course=" in a["href"]:
                    m = re.search(r"course=(\d+)", a["href"])
                    if m:
                        cid = m.group(1)
                        title = a.get_text().strip()
                        if cid not in courses_map:
                            courses_map[cid] = {
                                "id": cid,
                                "title": title or f"Course {cid}",
                                "url": f"{self.base_url}/course/view.php?id={cid}"
                            }
        except Exception as e:
            logger.warning(f"Profile course scraping fallback: {e}")

        # Method 3: HTML scraping fallback jika masih kosong
        if not courses_map:
            soup = BeautifulSoup(resp.text, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a["href"]
                if "/course/view.php?id=" in href:
                    m = re.search(r"id=(\d+)", href)
                    if m:
                        cid = m.group(1)
                        title = a.get_text().strip()
                        if title and cid not in courses_map:
                            courses_map[cid] = {
                                "id": cid,
                                "title": title,
                                "url": f"{self.base_url}/course/view.php?id={cid}"
                            }

        return list(courses_map.values())

    def scan_course_activities(self, course_id: str) -> List[Dict]:
        if not self.logged_in:
            self.login()

        course_url = f"{self.base_url}/course/view.php?id={course_id}"
        resp = self.session.get(course_url)
        soup = BeautifulSoup(resp.text, "html.parser")

        activities = []
        for sec in soup.find_all("li", class_=lambda c: c and "section" in c):
            sec_title_el = sec.find("h3", class_="sectionname")
            sec_title = sec_title_el.get_text().strip() if sec_title_el else sec.get("aria-label", "General")
            
            # Find resources (lecture materials) in this section
            section_resources = []
            for act in sec.find_all("li", class_=lambda c: c and "activity" in c):
                a_tag = act.find("a", href=True)
                if not a_tag:
                    continue
                act_url = a_tag["href"]
                act_title = a_tag.get_text().strip()
                classes = act.get("class", [])
                
                if any(c in classes for c in ["modtype_resource", "modtype_folder", "modtype_page", "modtype_url"]):
                    act_type = "resource"
                    for c in classes:
                        if c.startswith("modtype_"):
                            act_type = c.replace("modtype_", "")
                            break
                    section_resources.append({
                        "title": act_title,
                        "url": act_url,
                        "type": act_type
                    })

            # Find assignments in this section
            for act in sec.find_all("li", class_=lambda c: c and "modtype_assign" in c):
                a_tag = act.find("a", href=True)
                if not a_tag:
                    continue
                m = re.search(r"id=(\d+)", a_tag["href"])
                assign_id = m.group(1) if m else None
                activities.append({
                    "assign_id": assign_id,
                    "type": "assign",
                    "title": a_tag.get_text().strip(),
                    "url": a_tag["href"],
                    "section_title": sec_title,
                    "section_resources": section_resources
                })

            # Find quizzes in this section
            for act in sec.find_all("li", class_=lambda c: c and "modtype_quiz" in c):
                a_tag = act.find("a", href=True)
                if not a_tag:
                    continue
                m = re.search(r"id=(\d+)", a_tag["href"])
                quiz_id = m.group(1) if m else None
                activities.append({
                    "quiz_id": quiz_id,
                    "type": "quiz",
                    "title": a_tag.get_text().strip(),
                    "url": a_tag["href"],
                    "section_title": sec_title,
                    "section_resources": section_resources
                })

            # Find forums in this section
            for act in sec.find_all("li", class_=lambda c: c and "modtype_forum" in c):
                a_tag = act.find("a", href=True)
                if not a_tag:
                    continue
                m = re.search(r"id=(\d+)", a_tag["href"])
                forum_id = m.group(1) if m else None
                activities.append({
                    "forum_id": forum_id,
                    "type": "forum",
                    "title": a_tag.get_text().strip(),
                    "url": a_tag["href"],
                    "section_title": sec_title,
                    "section_resources": section_resources
                })
        return activities

    @staticmethod
    def _parse_label_value_table(table) -> Dict[str, str]:
        """
        Parse tabel Moodle format label : value.
        Baris bisa memakai <th> maupun <td>, tapi polanya konsisten:
        cell[0] = label (kadang berakhiran ':'), cell terakhir = nilai.
        """
        out = {}
        for tr in table.find_all("tr"):
            cells = tr.find_all(["th", "td"])
            # Tabel info kuis: 3 cell (label | ':' | nilai)
            # Tabel ringkasan attempt: 2 cell (label | nilai)
            if len(cells) < 2:
                continue
            label = " ".join(cells[0].get_text().split()).rstrip(":").strip()
            value = " ".join(cells[-1].get_text().split()).strip().lstrip(":").strip()
            if label and value:
                out[label] = value
        return out

    def get_quiz_detail(self, quiz_id: str) -> Dict:
        if not self.logged_in:
            self.login()

        view_url = f"{self.base_url}/mod/quiz/view.php?id={quiz_id}"
        resp = self.session.get(view_url)
        soup = BeautifulSoup(resp.text, "html.parser")

        # Sinyal paling andal: ada form/link ke startattempt.php (kuis bisa dikerjakan)
        has_start_link = bool(
            soup.find("form", action=lambda a: a and "startattempt" in a)
        ) or bool(
            soup.find("a", href=lambda h: h and "startattempt" in h)
        )

        # Teks tombol pengerjaan (untuk info ke user).
        # CATATAN: tombol bisa berbunyi "Kerjakan kuis" (attempt pertama) ATAU
        # "Mengerjakan kuis kembali" (retake). Karena itu keyword harus mencakup
        # "mengerjakan"/"retake"/"attempt", bukan cuma "kerjakan".
        attempt_keywords = ["kerjakan", "mengerjakan", "attempt", "retake", "coba lagi"]
        btn_text = ""
        for btn in soup.find_all(["button", "input", "a"]):
            txt = " ".join(btn.get_text().split())
            low = txt.lower()
            if any(k in low for k in attempt_keywords):
                btn_text = txt
                break

        can_attempt = has_start_link or bool(btn_text)

        # Pisahkan tabel info kuis vs tabel ringkasan attempt
        fields: Dict[str, str] = {}
        attempt_summary: Dict[str, str] = {}
        highest_grade_val = -1.0

        for tbl in soup.find_all("table"):
            classes = tbl.get("class") or []
            if "quizreviewsummary" in classes:
                parsed_att = self._parse_label_value_table(tbl)
                # Ambil tabel attempt yang memiliki nilai tertinggi (karena metode penilaian Moodle = Nilai Tertinggi)
                g_str = parsed_att.get("Nilai", "")
                m_g = re.search(r"(\d+(?:[,\.]\d+)?)", g_str)
                current_val = -1.0
                if m_g:
                    try:
                        current_val = float(m_g.group(1).replace(",", "."))
                    except ValueError:
                        pass
                
                # Simpan attempt pertama sebagai default fallback
                if not attempt_summary:
                    attempt_summary = parsed_att
                    highest_grade_val = current_val
                elif current_val > highest_grade_val:
                    highest_grade_val = current_val
                    attempt_summary = parsed_att
            elif not fields:
                fields = self._parse_label_value_table(tbl)

        # Ambil deskripsi/intro kuis bila ada
        intro_el = soup.find("div", id="intro")
        intro_text = " ".join(intro_el.get_text().split()) if intro_el else ""

        # ------------------------------------------------------------------
        # TAMBAHAN: kuis praktikum TIDAK memakai tabel info. Info-nya ada di
        # div.quizinfo dan <p class="text-start">, mis:
        #   "Diizinkan mengerjakan kuis: 2 Waktu pengerjaan: 10 min Metode..."
        # Tanpa ini, `fields` kosong dan durasi jatuh ke default 60 menit
        # (bug nyata: kuis 10 menit dibaca 60 menit).
        # ------------------------------------------------------------------
        quizinfo_text = ""
        for el in soup.find_all(
            ["div", "p", "span"],
            class_=lambda c: c and any(k in c for k in ("quizinfo", "text-start")),
        ):
            t = " ".join(el.get_text(" ", strip=True).split())
            if t and len(t) > len(quizinfo_text):
                quizinfo_text = t

        attempt_allowed = None
        m_allowed = re.search(
            r"(?:Diizinkan mengerjakan kuis|Attempts allowed)\s*[:\-]?\s*(\d+)",
            quizinfo_text,
            re.IGNORECASE,
        )
        if m_allowed:
            attempt_allowed = int(m_allowed.group(1))

        grading_method = ""
        m_grade = re.search(
            r"(?:Metode penilaian|Grading method)\s*[:\-]?\s*([A-Za-z ]+?)(?:\s*(?:\||$))",
            quizinfo_text,
            re.IGNORECASE,
        )
        if m_grade:
            grading_method = m_grade.group(1).strip()

        # Durasi: cari "10 min" / "60 menit" di quizinfo, lalu di seluruh halaman.
        time_limit_minutes = None
        search_sources = [quizinfo_text]
        for p in soup.find_all(["p", "div", "span"]):
            t = " ".join(p.get_text(" ", strip=True).split())
            if "waktu pengerjaan" in t.lower() or "time limit" in t.lower():
                search_sources.append(t)
        for src in search_sources:
            if not src:
                continue
            m_dur = re.search(r"(\d+)\s*(?:min|menit)", src, re.IGNORECASE)
            if m_dur:
                time_limit_minutes = int(m_dur.group(1))
                break

        # Hitung riwayat attempt yang sudah dilakukan dari tabel quizreviewsummary
        review_tables = soup.find_all("table", class_=lambda c: c and "quizreviewsummary" in c)
        attempts_done = len(review_tables)

        # Hitung sisa attempt
        remaining_attempts = None
        if attempt_allowed is not None:
            remaining_attempts = max(0, attempt_allowed - attempts_done) if can_attempt else 0

        # Lengkapi `fields` dari quizinfo supaya konsumen lama tetap dapat info
        if quizinfo_text:
            if time_limit_minutes and not fields.get("Durasi"):
                fields["Durasi"] = f"{time_limit_minutes} menit"
            if attempt_allowed and not fields.get("Kesempatan menjawab"):
                fields["Kesempatan menjawab"] = f"{attempt_allowed} x kesempatan"
            if grading_method and not fields.get("Metode penilaian"):
                fields["Metode penilaian"] = grading_method

        # Sertakan quizinfo di info_line kalau tabel info kosong
        if fields:
            parts = [f"{k}: {v}" for k, v in fields.items()]
        elif quizinfo_text:
            parts = [quizinfo_text]
        else:
            parts = []
        info_line = " | ".join(parts) if parts else "Kuis Terbuka"

        return {
            "quiz_id": quiz_id,
            "url": view_url,
            "can_attempt": can_attempt,
            "btn_text": btn_text,
            "fields": fields,
            "attempt_summary": attempt_summary,
            "intro_text": intro_text,
            "info": info_line,  # kompatibilitas ke belakang
            "quizinfo_text": quizinfo_text,
            "time_limit_minutes": time_limit_minutes,
            "attempt_allowed": attempt_allowed,
            "attempts_done": attempts_done,
            "remaining_attempts": remaining_attempts,
            "grading_method": grading_method,
        }

    def get_assignment_detail(self, assign_id: str, section_resources: Optional[List[Dict]] = None) -> Dict:
        if not self.logged_in:
            self.login()

        view_url = f"{self.base_url}/mod/assign/view.php?id={assign_id}"
        resp = self.session.get(view_url)
        soup = BeautifulSoup(resp.text, "html.parser")

        # 1. Parse tabel informasi status penugasan (Moodle Boost & legacy)
        table_fields = {}
        for tbl in soup.find_all("table"):
            t_dict = self._parse_label_value_table(tbl)
            table_fields.update(t_dict)

        # Submission status
        status_row = soup.find("td", class_=lambda c: c and "submissionstatus" in c)
        submission_status = (
            table_fields.get("Status pengajuan")
            or table_fields.get("Submission status")
            or (status_row.get_text().strip() if status_row else "Belum ada ajuan yang dibuat")
        )

        # Time remaining
        time_remaining = (
            table_fields.get("Waktu tersisa")
            or table_fields.get("Time remaining")
            or ""
        )

        # Due date: coba dari tabel, div.activity-dates, atau tr
        due_date = (
            table_fields.get("Jatuh tempo")
            or table_fields.get("Batas waktu")
            or table_fields.get("Due date")
            or "No due date"
        )
        if due_date == "No due date":
            for date_item in soup.find_all(["div", "span"], class_=lambda cl: cl and any(k in cl for k in ["date-item", "activity-dates"])):
                txt = " ".join(date_item.get_text(" ", strip=True).split())
                if any(k in txt.lower() for k in ["jatuh tempo", "due date", "batas waktu"]):
                    m = re.search(r"(?:jatuh tempo|due date|batas waktu)\s*:\s*([^<\n]+)", txt, re.I)
                    if m:
                        due_date = m.group(1).strip()
                        break

        if due_date == "No due date":
            for tr in soup.find_all("tr"):
                th = tr.find("th")
                td = tr.find("td")
                if th and td:
                    th_text = th.get_text().strip().lower()
                    if "due date" in th_text or "batas waktu" in th_text or "jatuh tempo" in th_text:
                        due_date = td.get_text().strip()
                        break

        # Instructions / intro
        intro_el = soup.find("div", id="intro")
        intro_text = intro_el.get_text().strip() if intro_el else ""

        # Attached question files from lecturer
        lecturer_files = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if "pluginfile.php" in href and "introattachment" in href:
                filename = a.get_text().strip()
                lecturer_files.append({
                    "filename": filename,
                    "url": href
                })

        # Check if submission is open
        # Sinyal 1: Form / input ber-action editsubmission
        has_form_editsubmission = bool(
            soup.find("input", {"name": "action", "value": "editsubmission"})
            or soup.find("input", {"value": "editsubmission"})
            or soup.find("a", href=lambda h: h and "action=editsubmission" in str(h))
        )

        # Sinyal 2: Teks tombol (termasuk Gunadarma: 'Kirimkan Pengajuan (Tugas/Laporan)')
        SUBMIT_KEYWORDS = [
            "kirimkan pengajuan",
            "tambahkan pengajuan",
            "tambah pengajuan",
            "add submission",
            "edit submission",
            "ajukan tugas",
            "editsubmission",
        ]
        has_btn = False
        for btn in soup.find_all(["button", "input", "a"]):
            t = " ".join(btn.get_text(" ", strip=True).split()).lower()
            v = str(btn.get("value", "")).lower()
            comb = f"{t} {v}".strip()
            if any(k in comb for k in SUBMIT_KEYWORDS):
                has_btn = True
                break

        can_submit = has_form_editsubmission or has_btn

        detail = {
            "assign_id": assign_id,
            "url": view_url,
            "submission_status": submission_status,
            "due_date": due_date,
            "time_remaining": time_remaining,
            "intro_text": intro_text,
            "lecturer_files": lecturer_files,
            "can_submit": can_submit,
            "section_resources": section_resources or []
        }
        return detail

    def get_forum_detail(self, forum_id: str, section_resources: Optional[List[Dict]] = None) -> Dict:
        if not self.logged_in:
            self.login()

        view_url = f"{self.base_url}/mod/forum/view.php?id={forum_id}"
        resp = self.session.get(view_url)
        soup = BeautifulSoup(resp.text, "html.parser")

        # Check alerts for cutoff / deadline passed
        cutoff_alerts = [
            "sudah mencapai batas waktu",
            "tidak dapat lagi mengirim ke forum",
            "past the cut-off date",
            "cannot post to this forum"
        ]
        page_text_lower = resp.text.lower()
        is_cutoff = any(alert in page_text_lower for alert in cutoff_alerts)

        # Parse discussions from table or links
        discuss_links = []
        table = soup.find("table")
        if table:
            headers = [th.get_text(strip=True).lower() for th in table.find_all("th")]
            idx_starter = next((i for i, h in enumerate(headers) if "dimulai" in h or "started" in h), 2)
            idx_last_post = next((i for i, h in enumerate(headers) if "terakhir" in h or "last post" in h), 3)
            idx_replies = next((i for i, h in enumerate(headers) if "balasan" in h or "replies" in h), 4)

            for tr in table.find_all("tr"):
                cells = tr.find_all("td")
                if not cells:
                    continue
                a = tr.find("a", href=lambda h: h and "discuss.php?d=" in h)
                if not a:
                    continue
                m = re.search(r"d=(\d+)", a["href"])
                d_id = m.group(1) if m else ""
                row_text = tr.get_text(separator=" ", strip=True).lower()
                is_locked = "dikunci" in row_text or "locked" in row_text
                starter_text = cells[idx_starter].get_text(separator=" ", strip=True) if idx_starter < len(cells) else ""
                last_poster_text = cells[idx_last_post].get_text(separator=" ", strip=True) if idx_last_post < len(cells) else ""
                replies_text = cells[idx_replies].get_text(separator=" ", strip=True) if idx_replies < len(cells) else "0"

                discuss_links.append({
                    "id": d_id,
                    "title": a.get_text().strip(),
                    "url": urljoin(view_url, a["href"]),
                    "is_locked": is_locked,
                    "starter": starter_text,
                    "last_poster": last_poster_text,
                    "replies": replies_text
                })
        else:
            for a in soup.find_all("a", href=True):
                if "discuss.php?d=" in a["href"]:
                    m = re.search(r"d=(\d+)", a["href"])
                    d_id = m.group(1) if m else ""
                    discuss_links.append({
                        "id": d_id,
                        "title": a.get_text().strip(),
                        "url": urljoin(view_url, a["href"]),
                        "is_locked": False,
                        "starter": "",
                        "last_poster": "",
                        "replies": "0"
                    })

        # Check if student already participated
        user_idents = [
            getattr(self, "user_fullname", "").lower().strip(),
            getattr(config, "STUDENT_NPM", "").strip().lower(),
            getattr(config, "STUDENT_NAME", "").lower().strip()
        ]
        user_idents = [x for x in user_idents if x]

        def is_user_match(txt: str) -> bool:
            t = txt.lower()
            return any(ident in t for ident in user_idents)

        has_user_posted = any(
            is_user_match(d.get("starter", "")) or is_user_match(d.get("last_poster", ""))
            for d in discuss_links
        )

        has_add_topic = (not is_cutoff) and bool(
            soup.find("a", href=lambda h: h and "post.php" in h and "forum=" in h) or
            soup.find("form", action=lambda a: a and "post.php" in a) or
            any("tambah topik" in b.get_text().lower() or "add a new discussion" in b.get_text().lower() for b in soup.find_all(["a", "button", "input"]))
        )

        intro_el = soup.find("div", id="intro") or soup.find("div", class_="generalbox")
        intro_text = intro_el.get_text(separator=" ", strip=True) if intro_el else ""

        is_all_locked = len(discuss_links) > 0 and all(d.get("is_locked", False) for d in discuss_links)
        is_postable = (not is_cutoff) and (not is_all_locked) and (has_add_topic or len(discuss_links) > 0)

        return {
            "forum_id": forum_id,
            "url": view_url,
            "title": soup.title.string.strip() if soup.title else f"Forum {forum_id}",
            "intro_text": intro_text,
            "discussions": discuss_links,
            "can_post": has_add_topic,
            "is_postable": is_postable,
            "is_cutoff": is_cutoff,
            "is_all_locked": is_all_locked,
            "already_participated": has_user_posted,
            "is_announcement": (not is_postable and len(discuss_links) == 0 and not has_user_posted),
            "section_resources": section_resources or []
        }

    def download_file(self, file_url: str, dest_path: Path) -> Path:
        if not self.logged_in:
            self.login()

        resp = self.session.get(file_url, stream=True)
        resp.raise_for_status()
        with open(dest_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
        return dest_path

    def get_submission_form_params(self, assign_id: str) -> Optional[Dict]:
        if not self.logged_in:
            self.login()

        edit_url = f"{self.base_url}/mod/assign/view.php?id={assign_id}&action=editsubmission"
        resp = self.session.get(edit_url)
        if resp.status_code != 200:
            logger.warning(f"Edit submission returned status {resp.status_code} for assign {assign_id}")
            return None

        soup = BeautifulSoup(resp.text, "html.parser")
        sesskey_inp = soup.find("input", {"name": "sesskey"})
        if not sesskey_inp:
            logger.warning(f"sesskey not found in edit form for assign {assign_id}")
            return None
        sesskey = sesskey_inp.get("value")

        # Parse filemanager config from JavaScript
        s15_script = ""
        for s in soup.find_all("script"):
            if s.string and "M.form_filemanager.init" in s.string:
                s15_script = s.string
                break

        fm_match = re.search(r"M\.form_filemanager\.init\(Y,\s*({.*?})\);", s15_script)
        if not fm_match:
            logger.warning("Filemanager init config not found.")
            return None

        fm_data = json.loads(fm_match.group(1))
        return {
            "sesskey": sesskey,
            "draft_itemid": fm_data.get("itemid"),
            "accepted_types": fm_data.get("accepted_types", []),
            "author": fm_data.get("author", self.user_fullname),
            "maxbytes": fm_data.get("maxbytes")
        }

    def upload_draft_file(self, draft_itemid: str, file_path: Path, sesskey: str, author: str, repo_id: str = "5") -> Dict:
        if not self.logged_in:
            self.login()

        upload_url = f"{self.base_url}/repository/repository_ajax.php?action=upload"
        filename = file_path.name
        
        # Content type determination
        ctype = "application/octet-stream"
        if filename.endswith(".pdf"):
            ctype = "application/pdf"
        elif filename.endswith(".docx"):
            ctype = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

        with open(file_path, "rb") as f:
            files = {
                "repo_upload_file": (filename, f, ctype)
            }
            payload = {
                "title": filename,
                "author": author,
                "license": "allrightsreserved",
                "itemid": draft_itemid,
                "repo_id": repo_id,
                "p_action": "upload",
                "sesskey": sesskey
            }
            res = self.session.post(upload_url, data=payload, files=files)
            res.raise_for_status()
            return res.json()

    def submit_assignment(self, assign_id: str, sesskey: str, draft_itemid: str) -> bool:
        if not self.logged_in:
            self.login()

        submit_url = f"{self.base_url}/mod/assign/view.php"
        payload = {
            "id": assign_id,
            "action": "savesubmission",
            "sesskey": sesskey,
            "_qf__mod_assign_submission_form": "1",
            "files_filemanager": draft_itemid,
            "submitbutton": "Simpan perubahan"
        }
        res = self.session.post(submit_url, data=payload)
        return res.status_code == 200 and "error" not in res.url
