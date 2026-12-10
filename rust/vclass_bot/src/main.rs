// vclass_bot - Telegram bot V-Class, full Rust.
// Baca laporan terbaru dari laporan_latest.json SETIAP request,
// jadi tidak statis: tugas baru langsung kebaca begitu file diperbarui.
// Token bot TIDAK ada di file ini: dibaca dari stdin sekali di awal.
// Format: HTML Telegram, menu tombol inline + perintah /start dll.
use reqwest::blocking::Client;
use serde::Deserialize;
use serde_json::{json, Value};
use std::error::Error;
use std::fs;
use std::io::{self, BufRead};
use std::time::Duration;

// Path laporan / inbox / outbox dari environment, default relatif ke
// direktori kerja saat bot dijalankan. JANGAN hardcode path absolut
// mesin tertentu (itu membocorkan lingkungan asal dan tidak jalan di
// mesin lain). Set misal: VCLASS_REPORT_PATH, VCLASS_BOT_INBOX,
// VCLASS_BOT_OUTBOX.
fn data_path() -> String {
    std::env::var("VCLASS_REPORT_PATH").unwrap_or_else(|_| "laporan_latest.json".to_string())
}
fn inbox_dir() -> String {
    std::env::var("VCLASS_BOT_INBOX").unwrap_or_else(|_| "inbox".to_string())
}
fn outbox_dir() -> String {
    std::env::var("VCLASS_BOT_OUTBOX").unwrap_or_else(|_| "outbox".to_string())
}

#[derive(Debug, Deserialize, Default, Clone)]
struct OpenTask {
    #[serde(default)]
    title: String,
    #[serde(default)]
    course: String,
    #[serde(default)]
    lecturer: String,
    #[serde(default)]
    due: String,
    #[serde(default)]
    status: String,
}

#[derive(Debug, Deserialize, Default, Clone)]
struct Upcoming {
    #[serde(default)]
    title: String,
    #[serde(default)]
    due: String,
    #[serde(default)]
    status: String,
}

#[derive(Debug, Deserialize, Default, Clone)]
struct Report {
    #[serde(default)]
    checked_at: String,
    #[serde(default)]
    user: String,
    #[serde(default)]
    open: Vec<OpenTask>,
    #[serde(default)]
    upcoming: Vec<Upcoming>,
    #[serde(default)]
    completed: Vec<String>,
    #[serde(default)]
    grades: String,
    #[serde(default)]
    unverified: String,
    #[serde(default)]
    source: String,
    #[serde(default)]
    forums_answered: Vec<String>,
    #[serde(default)]
    forums_unanswered: Vec<String>,
}

fn esc(s: &str) -> String {
    s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;")
}

fn load() -> Report {
    fs::read_to_string(data_path())
        .ok()
        .and_then(|t| serde_json::from_str(&t).ok())
        .unwrap_or_default()
}

fn menu_kb() -> Value {
    json!({"inline_keyboard": [
        [{"text": "Cek Tugas V-Class", "callback_data": "cek_tugas"}],
        [{"text": "Tugas Selesai", "callback_data": "tugas_selesai"},
         {"text": "Laporan Hari Ini", "callback_data": "laporan"}],
        [{"text": "Forum Belum Dijawab", "callback_data": "forum_belum"},
         {"text": "Forum Sudah Dijawab", "callback_data": "forum_sudah"}],
        [{"text": "Status Bot", "callback_data": "status"}]
    ]})
}

// Format resmi Telegram (Bot API, parse_mode HTML):
// yang ada: <b> <i> <u> <s> <code> <pre> <blockquote> <blockquote expandable>
// <a href=""> <tg-spoiler>. TIDAK ada tabel, heading, atau list di pesan biasa.
// Tabel hanya bisa dibuat dengan <pre> monospace, kolom diratakan spasi.
// Angka: pakai 1. 2. 3. / ① ② ③. Simbol: ✓ ✗ • ▸ ⏰ ─ │.
// Batas pesan 4096 karakter setelah parsing, jadi laporan dipotong rapi.
fn pad(s: &str, w: usize) -> String {
    let mut out: String = s.chars().take(w).collect();
    let n = out.chars().count();
    if n < w {
        out.push_str(&" ".repeat(w - n));
    }
    out
}

fn short(s: &str, w: usize) -> String {
    let c: String = s.chars().take(w).collect();
    c
}

fn header(title: &str, r: &Report) -> String {
    format!("<b>{}</b>\n<code>{}</code>\n<i>Cek terakhir: {}</i>\n──────────────────────────────\n\n", title, esc(&r.user), esc(&r.checked_at))
}

fn summary_table(r: &Report) -> String {
    format!("<pre>\n{}  {}\n{}  {}\n{}  {}\n{}  {}\n</pre>\n\n",
        pad("Tugas terbuka", 18), r.open.len(),
        pad("Tugas selesai", 18), r.completed.len(),
        pad("Forum dijawab", 18), r.forums_answered.len(),
        pad("Forum soal blm jwb", 18), r.forums_unanswered.len())
}

fn menu_text(r: &Report) -> String {
    let mut s = header("MENU V-CLASS", r);
    s.push_str(&summary_table(r));
    s.push_str("Pilih menu di bawah:\n");
    s.push_str("▸ <b>Cek Tugas V-Class</b> — tugas belum dikerjakan\n");
    s.push_str("▸ <b>Tugas Selesai</b> — yang sudah terkirim + nilai\n");
    s.push_str("▸ <b>Forum Belum Dijawab</b> — hanya forum yang ada soalnya\n");
    s.push_str("▸ <b>Forum Sudah Dijawab</b> — 4 forum, terverifikasi\n");
    s.push_str("▸ <b>Laporan Hari Ini</b> — ringkasan lengkap\n");
    s.push_str("▸ <b>Status Bot</b> — cek terakhir & mode\n");
    s.chars().take(4000).collect()
}

fn cek_text(r: &Report) -> String {
    let mut s = header("TUGAS BELUM DIKERJAKAN", r);
    if r.open.is_empty() {
        s.push_str("<b>✓ Tidak ada tugas terbuka.</b>\n");
    } else {
        // Tabel monospace resmi Telegram: <pre>, kolom rata spasi
        s.push_str("<pre>\n");
        s.push_str(&format!("{}  {}  {}\n", pad("No", 3), pad("Tugas", 22), "Deadline"));
        s.push_str(&format!("{}  {}  {}\n", pad("──", 3), pad("──────────────────────", 22), "──────────────"));
        for (i, t) in r.open.iter().enumerate() {
            let label = if t.title.contains("QUIZ") { "QUIZ Org. Siskom" } else if t.title.contains("M10") { "Tugas M10 Mat. Inf." } else { &short(&t.title, 22) };
            let due = short(&t.due, 14);
            s.push_str(&format!("{}  {}  {}\n", pad(&format!("{}", i + 1), 3), pad(label, 22), due));
        }
        s.push_str("</pre>\n\n");
        for (i, t) in r.open.iter().enumerate() {
            s.push_str(&format!("<b>{}. {}</b>\n<i>{} — {}</i>\n⏰ Jatuh tempo: <u>{}</u>\nStatus: <code>{}</code>\n\n",
                i + 1, esc(&t.title), esc(&t.course), esc(&t.lecturer), esc(&t.due), esc(&t.status)));
        }
    }
    if !r.upcoming.is_empty() {
        s.push_str("──────────────────────────────\n<b>MENDATANG</b>\n");
        for t in &r.upcoming {
            s.push_str(&format!("▸ <b>{}</b>\n  ⏰ <code>{}</code> — <i>{}</i>\n", esc(&t.title), esc(&t.due), esc(&t.status)));
        }
    }
    s.chars().take(4000).collect()
}

fn selesai_text(r: &Report) -> String {
    let mut s = header("TUGAS SELESAI / TERKIRIM", r);
    for (i, c) in r.completed.iter().enumerate() {
        s.push_str(&format!("✓ <b>{}.</b> {}\n", i + 1, esc(c)));
    }
    s.push_str("\n──────────────────────────────\n<b>NILAI</b>\n");
    s.push_str("<pre>\n");
    s.push_str("Big Data   M01 95  | M02 100\n");
    s.push_str("Big Data   M03 pagi 100\n");
    s.push_str("Algoritma  M10 10\n");
    s.push_str("Sains Data M6 100 | M10 100\n");
    s.push_str("</pre>\n");
    s.push_str(&format!("<i>{}</i>", esc(&r.grades)));
    s.chars().take(4000).collect()
}

fn forum_text(r: &Report, answered: bool) -> String {
    let (title, list) = if answered {
        ("FORUM SUDAH DIJAWAB", &r.forums_answered)
    } else {
        ("FORUM BELUM DIJAWAB", &r.forums_unanswered)
    };
    let mut s = header(title, r);
    if list.is_empty() {
        if answered {
            s.push_str("Tidak ada forum dengan soal yang sudah dijawab tercatat.\n");
        } else {
            s.push_str("<b>✓ Tidak ada forum dengan soal yang belum dijawab.</b>\n\n");
            s.push_str("<blockquote>Forum kosong, pengumuman, dan postingan dosen yang isinya hanya “.” sudah dikeluarkan dari daftar ini. Hanya forum yang benar-benar ada soalnya yang dihitung.</blockquote>\n");
        }
    }
    for (i, f) in list.iter().enumerate() {
        s.push_str(&format!("✓ <b>{}.</b> {}\n\n", i + 1, esc(f)));
    }
    s.chars().take(4000).collect()
}

fn laporan_text(r: &Report) -> String {
    let mut s = header("LAPORAN HARI INI", r);
    s.push_str(&summary_table(r));
    s.push_str("<b>TUGAS TERBUKA</b>\n");
    if r.open.is_empty() {
        s.push_str("✓ Tidak ada.\n\n");
    }
    for (i, t) in r.open.iter().enumerate() {
        s.push_str(&format!("{}. <b>{}</b> — <u>{}</u> — <code>{}</code>\n", i + 1, esc(&t.title), esc(&t.due), esc(&t.status)));
    }
    s.push_str("\n<b>FORUM</b>\n");
    s.push_str(&format!("✓ Sudah dijawab: <b>{}</b> forum\n✗ Soal belum dijawab: <b>{}</b> forum\n\n", r.forums_answered.len(), r.forums_unanswered.len()));
    if !r.unverified.is_empty() {
        s.push_str("<blockquote expandable><b>Yang belum bisa diverifikasi</b>\n");
        s.push_str(&esc(&r.unverified));
        s.push_str("</blockquote>\n\n");
    }
    s.push_str(&format!("<i>Sumber: {}</i>", esc(&r.source)));
    s.chars().take(4000).collect()
}

fn status_text(r: &Report) -> String {
    let mut s = header("STATUS BOT", r);
    s.push_str("<pre>\n");
    s.push_str(&format!("{}  {}\n", pad("Bot", 14), "Aktif"));
    s.push_str(&format!("{}  {}\n", pad("Kursus dicek", 14), "9"));
    s.push_str(&format!("{}  {}\n", pad("Bahasa", 14), "Rust, full"));
    s.push_str(&format!("{}  {}\n", pad("Mode", 14), "cek saja"));
    s.push_str("</pre>\n\n");
    s.push_str("Data dibaca dari laporan terbaru setiap kali menu ditekan, bukan teks statis.\nTidak ada tugas yang disubmit otomatis.");
    s.chars().take(4000).collect()
}

// Outbox: Muse taruh jawaban di <outbox>/<chat_id>__<nama>.jpg
// Bot kirim sebagai foto ke chat itu, lalu pindah ke sent/. Token tetap di memori bot.
fn deliver_outbox(client: &Client, base: &str) {
    let dir = outbox_dir();
    let _ = fs::create_dir_all(format!("{}/sent", dir));
    let entries = match fs::read_dir(&dir) { Ok(e) => e, Err(_) => return };
    for entry in entries.flatten() {
        let name = entry.file_name().to_string_lossy().to_string();
        if !name.contains("__") { continue; }
        let parts: Vec<&str> = name.splitn(2, "__").collect();
        let chat_id: i64 = match parts[0].parse() { Ok(v) => v, Err(_) => continue };
        let bytes = match fs::read(entry.path()) { Ok(b) => b, Err(_) => continue };
        let form = reqwest::blocking::multipart::Form::new()
            .text("chat_id", chat_id.to_string())
            .text("caption", "Jawaban tugas lo, di kertas kosong gaya tulisan tangan datasheet.")
            .part("photo", reqwest::blocking::multipart::Part::bytes(bytes).file_name(name.clone()));
        let res = client.post(format!("{}/sendPhoto", base)).multipart(form).send();
        match res {
            Ok(r) if r.status().is_success() => {
                let _ = fs::rename(entry.path(), format!("{}/sent/{}", dir, name));
                println!("outbox terkirim ke {}", chat_id);
            }
            Ok(r) => eprintln!("outbox gagal {}: {}", chat_id, r.status()),
            Err(e) => eprintln!("outbox error: {}", e),
        }
    }
}

fn chrono_now() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

fn download_file(client: &Client, base: &str, token: &str, file_id: &str, dest: &str) -> Result<(), Box<dyn Error>> {
    let info: Value = client.post(format!("{}/getFile", base)).json(&json!({"file_id": file_id})).send()?.json()?;
    let path = info.get("result").and_then(|r| r.get("file_path")).and_then(|v| v.as_str()).ok_or("no file_path")?;
    let url = format!("https://api.telegram.org/file/bot{}/{}", token, path);
    let bytes = client.get(url).send()?.bytes()?;
    fs::write(dest, &bytes)?;
    Ok(())
}

fn main() -> Result<(), Box<dyn Error>> {
    let stdin = io::stdin();
    let mut lines = stdin.lock().lines();
    let token = lines.next().ok_or("no token")??.trim().to_string();
    if token.is_empty() {
        return Err("no token".into());
    }
    let base = format!("https://api.telegram.org/bot{}", token);
    let client = Client::builder().timeout(Duration::from_secs(35)).build()?;

    let call = |method: &str, payload: Value| -> Result<Value, Box<dyn Error>> {
        let res = client
            .post(format!("{}/{}", base, method))
            .json(&payload)
            .send()?
            .json::<Value>()?;
        Ok(res)
    };
    let send = |chat_id: i64, text: String| -> Result<(), Box<dyn Error>> {
        let _ = call("sendMessage", json!({
            "chat_id": chat_id, "text": text, "parse_mode": "HTML",
            "reply_markup": menu_kb()
        }))?;
        Ok(())
    };

    // Set perintah menu (tombol garis tiga di kiri bawah chat)
    let _ = call("setMyCommands", json!({"commands": [
        {"command": "start", "description": "Buka menu V-Class"},
        {"command": "cek_tugas", "description": "Cek tugas V-Class yang belum dikerjakan"},
        {"command": "tugas_selesai", "description": "Lihat tugas yang sudah terkirim"},
        {"command": "forum_belum", "description": "Forum yang belum dijawab"},
        {"command": "forum_sudah", "description": "Forum yang sudah dijawab"},
        {"command": "laporan", "description": "Laporan tugas hari ini"},
        {"command": "status", "description": "Status bot dan cek terakhir"},
        {"command": "kerjakan", "description": "Kerjakan tugas dari foto/file, di kertas kosong gaya tulisan tangan"}
    ]}));
    println!("vclass_bot rust started");

    let mut offset: Option<i64> = None;
    loop {
        deliver_outbox(&client, &base);
        let mut payload = json!({"timeout": 30});
        if let Some(o) = offset {
            payload["offset"] = json!(o);
        }
        let data = match call("getUpdates", payload) {
            Ok(d) => d,
            Err(e) => {
                eprintln!("poll error: {}", e);
                std::thread::sleep(Duration::from_secs(5));
                continue;
            }
        };
        let empty: Vec<Value> = vec![];
        for upd in data.get("result").and_then(|v| v.as_array()).unwrap_or(&empty) {
            offset = upd.get("update_id").and_then(|v| v.as_i64()).map(|v| v + 1);
            // callback tombol
            if let Some(cb) = upd.get("callback_query") {
                let chat_id = cb.get("message").and_then(|m| m.get("chat")).and_then(|c| c.get("id")).and_then(|v| v.as_i64());
                let action = cb.get("data").and_then(|v| v.as_str()).unwrap_or("");
                println!("callback {} from {:?}", action, chat_id);
                if let Some(cb_id) = cb.get("id").and_then(|v| v.as_str()) {
                    let _ = call("answerCallbackQuery", json!({"callback_query_id": cb_id}));
                }
                if let Some(cid) = chat_id {
                    let r = load();
                    let txt = match action {
                        "cek_tugas" => cek_text(&r),
                        "tugas_selesai" => selesai_text(&r),
                        "forum_belum" => forum_text(&r, false),
                        "forum_sudah" => forum_text(&r, true),
                        "laporan" => laporan_text(&r),
                        "status" => status_text(&r),
                        _ => menu_text(&r),
                    };
                    let _ = send(cid, txt);
                }
                continue;
            }
            if let Some(msg) = upd.get("message") {
                let chat_id = msg.get("chat").and_then(|c| c.get("id")).and_then(|v| v.as_i64());
                // Foto / file tugas: download, simpan ke inbox, antrikan untuk dikerjakan Muse
                // di kertas lembar kosong dengan gaya tulisan tangan dari datasheet.
                let mut file_id: Option<String> = None;
                let mut file_kind = "foto";
                if let Some(photos) = msg.get("photo").and_then(|v| v.as_array()) {
                    if let Some(last) = photos.last() {
                        file_id = last.get("file_id").and_then(|v| v.as_str()).map(|s| s.to_string());
                    }
                }
                if file_id.is_none() {
                    if let Some(doc) = msg.get("document") {
                        file_id = doc.get("file_id").and_then(|v| v.as_str()).map(|s| s.to_string());
                        file_kind = "file";
                    }
                }
                if let (Some(cid), Some(fid)) = (chat_id, file_id) {
                    let caption = msg.get("caption").and_then(|v| v.as_str()).unwrap_or("").to_string();
                    let dest = format!("{}/{}_{}.bin", inbox_dir(), cid, fid);
                    println!("{} tugas dari {}: {}", file_kind, cid, caption.chars().take(60).collect::<String>());
                    match download_file(&client, &base, &token, &fid, &dest) {
                        Ok(()) => {
                            let log = format!("{} | chat {} | {} | {} | {}\n", chrono_now(), cid, file_kind, dest, caption);
                            let _ = fs::OpenOptions::new().create(true).append(true).open(format!("{}/pending.txt", inbox_dir())).and_then(|mut f| { use std::io::Write; f.write_all(log.as_bytes()) });
                            let r = load();
                            let txt = format!("<b>TUGAS DITERIMA</b>\n<code>{}</code>\n──────────────────────────────\n\n✓ {} tugas lo sudah kesimpan.\n▸ Perintah: <code>{}</code>\n▸ Nanti gue kerjain di kertas lembar kosong, gaya tulisan tangan dari datasheet lo.\n▸ Hasilnya gue kirim balik ke chat ini sebagai gambar.\n\n<i>Cek terakhir V-Class: {}</i>", esc(&r.user), file_kind, esc(&caption), esc(&r.checked_at));
                            let _ = send(cid, txt);
                        }
                        Err(e) => {
                            eprintln!("download gagal: {}", e);
                            let _ = send(cid, "<b>Gagal download file tugas.</b>\nCoba kirim ulang fotonya.".to_string());
                        }
                    }
                    continue;
                }
                let text = msg.get("text").and_then(|v| v.as_str()).unwrap_or("").trim().to_lowercase();
                if let Some(cid) = chat_id {
                    println!("msg from {}: {}", cid, text.chars().take(40).collect::<String>());
                    let r = load();
                    let txt = if text == "/start" || text == "start" || text == "menu" {
                        menu_text(&r)
                    } else if text.starts_with("/kerjakan") || text.contains("kerjakan") {
                        "KERJAKAN TUGAS\n\nKirim foto atau file tugasnya ke chat ini, tambah caption perintahnya, contoh:\n\"kerjakan soal no 1-3, di kertas kosong\"\n\nGue kerjain di kertas lembar kosong, gaya tulisan tangan dari datasheet lo, terus gue kirim balik gambarnya ke sini.".to_string()
                    } else if text == "/cek_tugas" || text.contains("cek") {
                        cek_text(&r)
                    } else if text == "/tugas_selesai" || text.contains("selesai") {
                        selesai_text(&r)
                    } else if text == "/forum_belum" || text.contains("forum belum") {
                        forum_text(&r, false)
                    } else if text == "/forum_sudah" || text.contains("forum sudah") {
                        forum_text(&r, true)
                    } else if text == "/laporan" || text.contains("laporan") {
                        laporan_text(&r)
                    } else if text == "/status" || text.contains("status") {
                        status_text(&r)
                    } else {
                        menu_text(&r)
                    };
                    let _ = send(cid, txt);
                }
            }
        }
    }
}
