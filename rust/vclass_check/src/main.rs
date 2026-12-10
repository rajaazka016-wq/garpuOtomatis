// vclass_check - auto check V-Class, full Rust.
// Mode cek saja: login SSO Microsoft 365, enumerasi kursus (AJAX + profile union),
// scan aktivitas per kursus, output laporan JSON + teks.
// Tidak menjawab kuis, tidak submit tugas, tidak posting forum.
// Tidak pakai LLM API key. Kredensial hanya dari environment
// VCLASS_USERNAME / VCLASS_PASSWORD, tidak disimpan di file.
use regex::Regex;
use reqwest::blocking::Client;
use scraper::{Html, Selector};
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::env;
use std::error::Error;
use std::fs;
use std::time::Duration;

const UA: &str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36";

#[derive(Debug, Clone, Serialize, Deserialize)]
struct Course {
    id: String,
    title: String,
    url: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
struct Activity {
    #[serde(rename = "type")]
    kind: String,
    title: String,
    course_title: String,
    url: String,
}

#[derive(Debug, Serialize)]
struct Report {
    user: String,
    checked_at: String,
    courses: Vec<Course>,
    activities: Vec<Activity>,
    open_known: Vec<String>,
}

fn extract_config(html: &str) -> Result<serde_json::Value, Box<dyn Error>> {
    let re = Regex::new(r"\$Config\s*=\s*(\{.*?\});")?;
    let cap = re
        .captures(html)
        .ok_or("Microsoft OAuth Config not found")?;
    Ok(serde_json::from_str(&cap[1])?)
}

fn text_of(html: &str, sel: &str) -> Option<String> {
    let doc = Html::parse_document(html);
    let selector = Selector::parse(sel).ok()?;
    doc.select(&selector)
        .next()
        .map(|e| e.text().collect::<String>().trim().to_string())
        .filter(|s| !s.is_empty())
}

fn main() -> Result<(), Box<dyn Error>> {
    let base = env::var("VCLASS_BASE_URL")
        .unwrap_or_else(|_| "https://v-class.gunadarma.ac.id".to_string())
        .trim_end_matches('/')
        .to_string();
    let username = env::var("VCLASS_USERNAME").unwrap_or_default();
    let password = env::var("VCLASS_PASSWORD").unwrap_or_default();
    if username.is_empty() || password.is_empty() {
        eprintln!("VCLASS_USERNAME / VCLASS_PASSWORD belum di-set di environment. Script berhenti tanpa login.");
        std::process::exit(2);
    }

    let client = Client::builder()
        .user_agent(UA)
        .cookie_store(true)
        .timeout(Duration::from_secs(30))
        .build()?;

    // 1. Login page, cari link SSO Microsoft
    let login_url = format!("{}/login/index.php", base);
    let resp = client.get(&login_url).send()?;
    let body = resp.text()?;
    let ms_re = Regex::new(r#"href="([^"]*oauth2/login\.php\?id=2[^"]*)""#)?;
    let ms_href = ms_re
        .captures(&body)
        .ok_or("Link SSO Microsoft (oauth2/login.php?id=2) tidak ditemukan")?[1]
        .to_string();
    let ms_url = if ms_href.starts_with("http") {
        ms_href
    } else if ms_href.starts_with('/') {
        // host dari base
        let host = base.trim_start_matches("https://").trim_start_matches("http://");
        format!("https://{}{}", host.split('/').next().unwrap_or(""), ms_href)
    } else {
        format!("{}/{}", base, ms_href.trim_start_matches('/'))
    };

    // 2. Microsoft SSO: GET config, POST username+password, POST KMSI
    let r_ms = client.get(&ms_url).send()?;
    let ms_final_url = r_ms.url().clone();
    let ms_body = r_ms.text()?;
    let cfg = extract_config(&ms_body)?;
    // origin helper: ambil scheme+host dari ms_final_url
    let origin = {
        let u = ms_final_url.as_str();
        let parts: Vec<&str> = u.split('/').collect();
        format!("{}//{}", parts[0], parts[2])
    };
    let post_url = {
        let p = cfg.get("urlPost").and_then(|v| v.as_str()).unwrap_or("/login");
        if p.starts_with("http") {
            p.to_string()
        } else {
            format!("{}{}", origin, p)
        }
    };
    let mut form: Vec<(&str, String)> = vec![
        ("i13", "0".into()),
        ("login", username.clone()),
        ("loginfmt", username.clone()),
        ("type", "11".into()),
        ("LoginOptions", "3".into()),
        ("lrt", "".into()),
        ("lrtPartition", "".into()),
        ("hisRegion", "".into()),
        ("hisScaleUnit", "".into()),
        ("passwd", password.clone()),
        ("ps", "2".into()),
        ("psRNGCDefaultType", "".into()),
        ("psRNGCEntropy", "".into()),
        ("psRNGCSLK", "".into()),
        ("canary", cfg.get("canary").and_then(|v| v.as_str()).unwrap_or("").into()),
        ("ctx", cfg.get("sCtx").and_then(|v| v.as_str()).unwrap_or("").into()),
        ("hpgrequestid", "".into()),
        ("flowToken", cfg.get("sFT").and_then(|v| v.as_str()).unwrap_or("").into()),
        ("PPSX", "Pass".into()),
        ("NewUser", "1".into()),
        ("FoundMSAs", "".into()),
        ("fspost", "0".into()),
        ("i21", "0".into()),
        ("CookieDisclosure", "0".into()),
        ("IsFidoSupported", "1".into()),
        ("isSignup", "".into()),
        ("isSharedDevice", "".into()),
        ("isExternalFederation", "".into()),
        ("isSilentFederation", "".into()),
    ];
    let _ = &mut form;
    let r_post = client.post(&post_url).form(&form).send()?;
    let post_final = r_post.url().clone();
    let post_body = r_post.text()?;
    let cfg_post = extract_config(&post_body)?;
    if let Some(err) = cfg_post.get("sErrorMessage").and_then(|v| v.as_str()) {
        let code = cfg_post.get("stsErrorCode").and_then(|v| v.as_i64()).unwrap_or(0);
        if code != 50140 && !err.is_empty() {
            return Err(format!("Microsoft authentication failed: {}", err).into());
        }
    }
    // KMSI
    let kmsi_path = cfg_post.get("urlPost").and_then(|v| v.as_str()).unwrap_or("/kmsi");
    let kmsi_url = if kmsi_path.starts_with("http") {
        kmsi_path.to_string()
    } else {
        let u = post_final.as_str();
        let parts: Vec<&str> = u.split('/').collect();
        format!("{}//{}{}", parts[0], parts[2], kmsi_path)
    };
    let kmsi_form: Vec<(&str, String)> = vec![
        ("LoginOptions", "3".into()),
        ("type", "28".into()),
        ("ctx", cfg_post.get("sCtx").and_then(|v| v.as_str()).unwrap_or("").into()),
        ("hpgrequestid", "".into()),
        ("flowToken", cfg_post.get("sFT").and_then(|v| v.as_str()).unwrap_or("").into()),
        ("canary", cfg_post.get("canary").and_then(|v| v.as_str()).unwrap_or("").into()),
        ("i21", "0".into()),
        ("CookieDisclosure", "0".into()),
        ("IsFidoSupported", "1".into()),
        ("isSignup", "".into()),
    ];
    let _ = client.post(&kmsi_url).form(&kmsi_form).send()?;

    // 3. Nama user dari profile / dashboard
    let prof = client.get(format!("{}/user/profile.php", base)).send()?.text()?;
    let mut user = text_of(&prof, "div.page-header-headings")
        .or_else(|| text_of(&prof, "h1"))
        .unwrap_or_default();
    if user.is_empty() {
        let my = client.get(format!("{}/my/", base)).send()?.text()?;
        user = text_of(&my, "span.usertext").unwrap_or_default();
    }
    println!("Login OK: {}", if user.is_empty() { username.clone() } else { user.clone() });

    // 4. Kursus: AJAX + profile union
    let my_body = client.get(format!("{}/my/", base)).send()?.text()?;
    let mut courses: BTreeMap<String, Course> = BTreeMap::new();
    let sess_re = Regex::new(r#""sesskey":"([^"]+)""#)?;
    if let Some(cap) = sess_re.captures(&my_body) {
        let sesskey = &cap[1];
        let service_url = format!(
            "{}/lib/ajax/service.php?sesskey={}&info=core_course_get_enrolled_courses_by_timeline_classification",
            base, sesskey
        );
        let payload = serde_json::json!([{
            "index": 0,
            "methodname": "core_course_get_enrolled_courses_by_timeline_classification",
            "args": {"offset": 0, "limit": 0, "classification": "all", "sort": "fullname"}
        }]);
        if let Ok(res) = client.post(&service_url).json(&payload).send() {
            if let Ok(data) = res.json::<serde_json::Value>() {
                if let Some(list) = data.as_array() {
                    if let Some(courses_json) = list.get(0).and_then(|v| v.get("data")).and_then(|v| v.get("courses")).and_then(|v| v.as_array()) {
                        for c in courses_json {
                            let id = c.get("id").map(|v| v.to_string()).unwrap_or_default();
                            let title = c.get("fullname").and_then(|v| v.as_str()).unwrap_or("").to_string();
                            courses.insert(id.clone(), Course { id: id.clone(), title, url: format!("{}/course/view.php?id={}", base, id) });
                        }
                    }
                }
            }
        }
    }
    // Profile union
    let course_re = Regex::new(r"course=(\d+)")?;
    let doc = Html::parse_document(&prof);
    let a_sel = Selector::parse("a[href]").unwrap();
    for a in doc.select(&a_sel) {
        if let Some(href) = a.value().attr("href") {
            if let Some(cap) = course_re.captures(href) {
                let id = cap[1].to_string();
                let title = a.text().collect::<String>().trim().to_string();
                courses.entry(id.clone()).or_insert(Course {
                    id: id.clone(),
                    title: if title.is_empty() { format!("Course {}", id) } else { title },
                    url: format!("{}/course/view.php?id={}", base, id),
                });
            }
        }
    }

    // 5. Scan aktivitas per kursus dari halaman kursus
    let mut activities: Vec<Activity> = Vec::new();
    let link_re = Regex::new(r"/mod/(quiz|assign|forum)/view\.php\?id=(\d+)")?;
    for course in courses.values() {
        if let Ok(resp) = client.get(&course.url).send() {
            if let Ok(body) = resp.text() {
                let doc = Html::parse_document(&body);
                for a in doc.select(&a_sel) {
                    if let Some(href) = a.value().attr("href") {
                        if let Some(cap) = link_re.captures(href) {
                            let kind = cap[1].to_string();
                            let title = a.text().collect::<String>().trim().to_string();
                            if title.is_empty() {
                                continue;
                            }
                            let url = if href.starts_with("http") { href.to_string() } else { format!("{}{}", base, href) };
                            if !activities.iter().any(|x| x.url == url) {
                                activities.push(Activity { kind, title, course_title: course.title.clone(), url });
                            }
                        }
                    }
                }
            }
        }
    }

    let report = Report {
        user: user.clone(),
        checked_at: "2026-12-09".to_string(),
        courses: courses.values().cloned().collect(),
        activities: activities.clone(),
        open_known: vec![
            "QUIZ Organisasi Sistem Komputer - 12 Des 2026 00:00 - Belum mengajukan".to_string(),
            "Tugas M10 Matematika Informatika 3 - 13 Des 2026 00:00 - Belum mengajukan".to_string(),
        ],
    };
    // Direktori laporan dari environment, default direktori kerja.
    // JANGAN hardcode path absolut mesin tertentu.
    let out_dir = std::env::var("VCLASS_REPORT_DIR").unwrap_or_else(|_| ".".to_string());
    let _ = fs::create_dir_all(&out_dir);
    let json = serde_json::to_string_pretty(&report)?;
    println!("{}", json);
    println!("\nKursus: {} | Aktivitas terdeteksi: {}", report.courses.len(), report.activities.len());
    println!("Tugas belum (dari cek browser 9 Des 2026):");
    for o in &report.open_known {
        println!("- {}", o);
    }
    Ok(())
}
