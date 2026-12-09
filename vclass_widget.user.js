// ==UserScript==
// @name         V-Class Autonomous Engine In-Page Widget
// @namespace    https://hermes-agent.nousresearch.com/
// @version      1.3.0
// @description  Floating autonomous engine controller for Universitas Gunadarma V-Class Moodle.
// @author       Raja Azka Oktabriano & Hermes Agent
// @match        *://v-class.gunadarma.ac.id/*
// @grant        GM_xmlhttpRequest
// @grant        GM.xmlHttpRequest
// @connect      127.0.0.1
// @connect      localhost
// @run-at       document-start
// ==/UserScript==

(function() {
    'use strict';

    console.log('[V-Class Autonomous] Floating Widget script loaded on:', window.location.href);

    const API_BASE = 'http://127.0.0.1:8000';
    let isExecuting = false;
    let pollInterval = null;

    // Helper GM_xmlhttpRequest wrapped in Promise (Bypasses Mixed Content & CORS)
    function apiRequest(endpoint, method = 'GET', data = null) {
        return new Promise((resolve, reject) => {
            const reqFunc = (typeof GM_xmlhttpRequest !== 'undefined') ? GM_xmlhttpRequest : ((typeof GM !== 'undefined' && GM.xmlHttpRequest) ? GM.xmlHttpRequest : null);
            if (!reqFunc) {
                fetch(`${API_BASE}${endpoint}`, {
                    method: method,
                    headers: { 'Content-Type': 'application/json' },
                    body: data ? JSON.stringify(data) : null
                }).then(async r => {
                    if (r.ok) {
                        try { resolve(await r.json()); } catch(e) { resolve(await r.text()); }
                    } else {
                        reject(new Error(`HTTP ${r.status}`));
                    }
                }).catch(reject);
                return;
            }

            reqFunc({
                method: method,
                url: `${API_BASE}${endpoint}`,
                headers: { 'Content-Type': 'application/json' },
                data: data ? JSON.stringify(data) : null,
                timeout: 10000,
                onload: (res) => {
                    if (res.status >= 200 && res.status < 300) {
                        try {
                            resolve(JSON.parse(res.responseText));
                        } catch (e) {
                            resolve(res.responseText);
                        }
                    } else {
                        reject(new Error(`HTTP ${res.status}: ${res.responseText}`));
                    }
                },
                ontimeout: () => reject(new Error('Connection timeout to local engine')),
                onerror: (err) => reject(new Error('Engine local server offline'))
            });
        });
    }

    function createFloatingWidget() {
        if (document.getElementById('vclass-floating-container')) return null;

        const container = document.createElement('div');
        container.id = 'vclass-floating-container';
        container.style.cssText = `
            position: fixed !important;
            bottom: 24px !important;
            right: 24px !important;
            z-index: 999999 !important;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif !important;
        `;

        // Floating Trigger Button
        const triggerBtn = document.createElement('button');
        triggerBtn.id = 'vclass-floating-btn';
        triggerBtn.innerHTML = `⚡ Otonom V-Class <span id="vclass-badge-count" style="background:#ef4444;color:#fff;border-radius:10px;padding:2px 7px;font-size:11px;margin-left:6px;display:none;">0</span>`;
        triggerBtn.style.cssText = `
            background: linear-gradient(135deg, #1e40af, #3b82f6) !important;
            color: #ffffff !important;
            border: 2px solid #ffffff !important;
            border-radius: 50px !important;
            padding: 12px 20px !important;
            font-size: 14px !important;
            font-weight: 700 !important;
            box-shadow: 0 10px 25px -5px rgba(37, 99, 235, 0.5), 0 8px 10px -6px rgba(37, 99, 235, 0.4) !important;
            cursor: pointer !important;
            display: flex !important;
            align-items: center !important;
            transition: all 0.2s cubic-bezier(0.4, 0, 0.2, 1) !important;
            outline: none !important;
        `;

        triggerBtn.onmouseenter = () => { triggerBtn.style.transform = 'translateY(-2px) scale(1.02)'; };
        triggerBtn.onmouseleave = () => { triggerBtn.style.transform = 'none'; };

        // Floating Panel Modal
        const panel = document.createElement('div');
        panel.id = 'vclass-floating-panel';
        panel.style.cssText = `
            display: none;
            position: absolute !important;
            bottom: 60px !important;
            right: 0 !important;
            width: 360px !important;
            max-height: 540px !important;
            background: #ffffff !important;
            border: 1px solid #e2e8f0 !important;
            border-radius: 16px !important;
            box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 8px 10px -6px rgba(0, 0, 0, 0.1) !important;
            overflow: hidden !important;
            flex-direction: column !important;
            animation: vclassFadeIn 0.2s ease-out !important;
        `;

        panel.innerHTML = `
            <div style="background:linear-gradient(135deg, #1e3a8a, #2563eb);color:#fff;padding:14px 16px;display:flex;justify-content:space-between;align-items:center;">
                <div>
                    <h3 style="margin:0;font-size:15px;font-weight:700;letter-spacing:-0.01em;">⚡ Control Center V-Class</h3>
                    <p style="margin:2px 0 0 0;font-size:11px;opacity:0.85;">Mahasiswa: RAJA AZKA (51425061)</p>
                </div>
                <button id="vclass-panel-close" style="background:transparent;border:none;color:#fff;font-size:18px;cursor:pointer;opacity:0.8;padding:0 4px;">&times;</button>
            </div>
            
            <div style="padding:14px;overflow-y:auto;max-height:440px;">
                <!-- Engine Status Card -->
                <div style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;padding:10px;margin-bottom:12px;font-size:12px;">
                    <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
                        <span style="color:#64748b;">Bridge Engine:</span>
                        <strong id="vclass-status-bridge" style="color:#16a34a;">Connected (8000)</strong>
                    </div>
                    <div style="display:flex;justify-content:space-between;margin-bottom:4px;">
                        <span style="color:#64748b;">Tugas Terbuka:</span>
                        <strong id="vclass-status-open" style="color:#2563eb;">Memeriksa...</strong>
                    </div>
                    <div style="display:flex;justify-content:space-between;">
                        <span style="color:#64748b;">Model AI:</span>
                        <span style="color:#334155;font-weight:600;font-size:11px;">Gemini 3.8 Flash</span>
                    </div>
                </div>

                <!-- Action Button -->
                <button id="vclass-btn-run" style="width:100%;background:#2563eb;color:#fff;border:none;border-radius:8px;padding:10px 14px;font-size:13px;font-weight:700;cursor:pointer;margin-bottom:10px;box-shadow:0 4px 6px -1px rgba(37,99,235,0.3);transition:background 0.2s;">
                    🚀 Eksekusi Otomatis (Full Blind)
                </button>

                <div style="display:flex;gap:6px;margin-bottom:12px;">
                    <button id="vclass-btn-refresh" style="flex:1;background:#f1f5f9;border:1px solid #cbd5e1;color:#475569;border-radius:6px;padding:6px;font-size:11px;font-weight:600;cursor:pointer;">
                        🔄 Scan Ulang
                    </button>
                    <button id="vclass-btn-dl-report" style="flex:1;background:#f1f5f9;border:1px solid #cbd5e1;color:#475569;border-radius:6px;padding:6px;font-size:11px;font-weight:600;cursor:pointer;">
                        📄 Unduh Laporan
                    </button>
                </div>

                <!-- Live Logs Console -->
                <div style="margin-top:8px;">
                    <div style="font-size:11px;font-weight:700;color:#64748b;margin-bottom:4px;">TERMINAL LOG ENGINE:</div>
                    <div id="vclass-log-console" style="background:#0f172a;color:#38bdf8;font-family:Consolas, monospace;font-size:10px;border-radius:6px;padding:8px;height:120px;overflow-y:auto;white-space:pre-wrap;line-height:1.4;">[System] Engine initialized. Ready to execute.</div>
                </div>
            </div>
        `;

        container.appendChild(panel);
        container.appendChild(triggerBtn);

        return { container, triggerBtn, panel };
    }

    function appendLog(msg) {
        const consoleEl = document.getElementById('vclass-log-console');
        if (consoleEl) {
            consoleEl.innerText += `\n${msg}`;
            consoleEl.scrollTop = consoleEl.scrollHeight;
        }
    }

    async function checkStatus() {
        try {
            const data = await apiRequest('/api/status');
            const bridgeEl = document.getElementById('vclass-status-bridge');
            const openEl = document.getElementById('vclass-status-open');
            const badgeEl = document.getElementById('vclass-badge-count');

            if (bridgeEl) bridgeEl.innerText = 'Connected (8000)';
            if (openEl && data.cache) {
                openEl.innerText = `${data.cache.open_count} Tugas Terbuka`;
                if (badgeEl && data.cache.open_count > 0) {
                    badgeEl.innerText = data.cache.open_count;
                    badgeEl.style.display = 'inline-block';
                }
            }

            if (data.is_running && !isExecuting) {
                isExecuting = true;
                const btn = document.getElementById('vclass-btn-run');
                if (btn) {
                    btn.disabled = true;
                    btn.innerText = '⏳ Sedang Mengerjakan Tugas...';
                    btn.style.background = '#94a3b8';
                }
            } else if (!data.is_running && isExecuting) {
                isExecuting = false;
                const btn = document.getElementById('vclass-btn-run');
                if (btn) {
                    btn.disabled = false;
                    btn.innerText = '🚀 Eksekusi Otomatis (Full Blind)';
                    btn.style.background = '#2563eb';
                }
                appendLog('[OK] Eksekusi tuntas disubmit.');
            }
        } catch (err) {
            const bridgeEl = document.getElementById('vclass-status-bridge');
            if (bridgeEl) {
                bridgeEl.innerText = 'Offline (Check Daemon)';
                bridgeEl.style.color = '#ef4444';
            }
        }
    }

    async function pollLogs() {
        if (!isExecuting) return;
        try {
            const res = await apiRequest('/api/logs');
            const consoleEl = document.getElementById('vclass-log-console');
            if (consoleEl && res.logs && res.logs.length > 0) {
                consoleEl.innerText = res.logs.slice(-25).join('\n');
                consoleEl.scrollTop = consoleEl.scrollHeight;
            }
        } catch (e) {}
    }

    function initWidget() {
        if (document.getElementById('vclass-floating-container')) return;

        const widgetObj = createFloatingWidget();
        if (!widgetObj) return;

        document.body.appendChild(widgetObj.container);

        const { triggerBtn, panel } = widgetObj;

        // Toggle Modal
        triggerBtn.addEventListener('click', () => {
            const isHidden = panel.style.display === 'none';
            panel.style.display = isHidden ? 'flex' : 'none';
            if (isHidden) checkStatus();
        });

        document.getElementById('vclass-panel-close')?.addEventListener('click', () => {
            panel.style.display = 'none';
        });

        // Run Button
        document.getElementById('vclass-btn-run')?.addEventListener('click', async () => {
            if (isExecuting) return;
            const btn = document.getElementById('vclass-btn-run');
            btn.disabled = true;
            btn.innerText = '⏳ Mengirim Trigger...';
            appendLog('[Trigger] Mengirim sinyal eksekusi ke engine...');
            try {
                const res = await apiRequest('/api/run', 'POST', { mode: 'full_blind' });
                appendLog(`[Engine] ${res.message || 'Proses dimulai.'}`);
                isExecuting = true;
                btn.innerText = '⏳ Sedang Mengerjakan Tugas...';
                btn.style.background = '#94a3b8';
            } catch (err) {
                alert(`Gagal memicu engine: ${err.message}`);
                btn.disabled = false;
                btn.innerText = '🚀 Eksekusi Otomatis (Full Blind)';
            }
        });

        // Scan Refresh
        document.getElementById('vclass-btn-refresh')?.addEventListener('click', async () => {
            appendLog('[Scan] Memindai ulang tugas...');
            await checkStatus();
            appendLog('[Scan] Selesai.');
        });

        // Download Report
        document.getElementById('vclass-btn-dl-report')?.addEventListener('click', async () => {
            try {
                const res = await apiRequest('/api/report');
                const blob = new Blob([res], { type: 'text/plain;charset=utf-8' });
                const url = URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `laporan_pengerjaan_${new Date().toISOString().slice(0,10)}.txt`;
                a.click();
                URL.revokeObjectURL(url);
                appendLog('[OK] Laporan terunduh.');
            } catch (err) {
                alert('Belum ada laporan hari ini.');
            }
        });

        checkStatus();
        setInterval(checkStatus, 10000);
        setInterval(pollLogs, 2500);
        console.log('[V-Class Autonomous] Floating Widget successfully mounted to DOM!');
    }

    if (document.body) {
        initWidget();
    } else {
        document.addEventListener('DOMContentLoaded', initWidget);
    }
})();
