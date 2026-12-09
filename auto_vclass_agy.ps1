$ErrorActionPreference = "Stop"

$WorkDir = "C:\Users\Hp\Documents\devMode\forkVclassAutomation"
$PyExe   = "$WorkDir\.venv\Scripts\python.exe"
$CliPath = "$WorkDir\agy_cli.py"
$LogFile = "$WorkDir\auto_agy.log"
$ConvId  = "969e038c-0c4d-4a34-a01c-0d592d35a60b"
$Prompt  = "cek semua aktivitas V-Class yang tersedia pakai forkVclassAutomation (vclass-agy), jika ada kerjakan!"

function Write-AutoLog([string]$Message) {
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Add-Content -Path $LogFile -Value "[$ts] $Message" -Encoding UTF8
}

Set-Location $WorkDir
Write-AutoLog "=== Memulai pengecekan terjadwal V-Class ==="

# 1. Pre-check 0 token via agy_cli.py scan
try {
    $rawOut = & $PyExe $CliPath scan 2>&1 | Out-String
    $jsonStart = $rawOut.IndexOf("{")
    if ($jsonStart -lt 0) {
        Write-AutoLog "ERROR: Output scan tidak mengandung JSON valid. Raw: $($rawOut.Trim())"
        exit 1
    }
    $scanJson = $rawOut.Substring($jsonStart) | ConvertFrom-Json
    if (-not $scanJson.ok) {
        Write-AutoLog "ERROR: Scan gagal: $($scanJson.error)"
        exit 1
    }
    $openCount = [int]$scanJson.counts.open
    Write-AutoLog "Hasil scan: open=$openCount, completed=$($scanJson.counts.completed), locked=$($scanJson.counts.locked)"
} catch {
    Write-AutoLog "ERROR saat scan: $_"
    exit 1
}

if ($openCount -le 0) {
    Write-AutoLog "Tidak ada aktivitas terbuka. Selesai tanpa memanggil agy (0 token)."
    exit 0
}

# 2. Ada aktivitas terbuka -> jalankan official agy.exe CLI
Write-AutoLog "Ditemukan $openCount aktivitas terbuka. Menjalankan agy CLI..."
try {
    $agyOut = & agy.exe -r $ConvId -p $Prompt --mode auto --dangerously-skip-permissions --print-timeout 900s 2>&1 | Out-String
    Write-AutoLog "AGY selesai dijalankan. Ringkasan output:`n$($agyOut.Trim())"
} catch {
    Write-AutoLog "ERROR saat menjalankan agy.exe: $_"
    exit 1
}
