<#
  Noor launcher (Windows). Double-click start-noor.bat, or run in PowerShell:

    .\start-noor.ps1                 # start Noor (first run sets everything up)
    .\start-noor.ps1 -Setup          # (re)install, download sources, re-index, rebuild the app
    .\start-noor.ps1 -Update         # git pull + reinstall + rebuild + index anything new
    .\start-noor.ps1 -AddToStartup   # also start Noor when you sign in to Windows
    .\start-noor.ps1 -NoBrowser      # don't open the browser

  Then on your phone (Tailscale on): open the https://<pc-name>.<tailnet>.ts.net address printed below.
#>
param([switch]$Setup, [switch]$Update, [switch]$AddToStartup, [switch]$NoBrowser, [int]$Port = 8000)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
function Step($msg) { Write-Host "`n== $msg" -ForegroundColor Yellow }
function Ok($msg)   { Write-Host "   $msg" -ForegroundColor Green }
function Warn($msg) { Write-Host "   $msg" -ForegroundColor DarkYellow }
function Run($exe, [string[]]$argv) { & $exe @argv; if ($LASTEXITCODE -ne 0) { throw "$exe $($argv -join ' ') failed ($LASTEXITCODE)" } }

# ---- 1. Python environment --------------------------------------------------------------
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Step "Creating the Python environment (first run)"
    if (Get-Command py -ErrorAction SilentlyContinue) { Run py @("-3", "-m", "venv", ".venv") } else { Run python @("-m", "venv", ".venv") }
    $Setup = $true
}
if ($Update) { Step "Getting the latest code"; Run git @("pull", "--ff-only") }
if ($Setup -or $Update) { Step "Installing Python packages"; Run $py @("-m", "pip", "install", "-q", "-e", ".[dev]") }

# ---- 2. Settings (.env) -------------------------------------------------------------------
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Step "Created .env. Fill in NOOR_LIBRARY, ANTHROPIC_API_KEY (optional) and NOOR_ACCESS_CODE."
    Start-Process notepad ".env" -Wait
}

# ---- 3. Ollama (embeddings, and the free local model) ----------------------------------
Step "Checking Ollama"
function OllamaUp { try { Invoke-RestMethod "http://localhost:11434/api/tags" -TimeoutSec 2 | Out-Null; $true } catch { $false } }
if (-not (OllamaUp)) {
    if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) { throw "Ollama is not installed. Get it from https://ollama.com/download, then run this again." }
    Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden
    foreach ($i in 1..15) { Start-Sleep 1; if (OllamaUp) { break } }
}
if (-not (OllamaUp)) { throw "Ollama did not start. Open the Ollama app, then run this again." }
$have = (ollama list) -join "`n"
if ($have -notmatch "nomic-embed-text") { Step "Downloading the embedding model (once)"; Run ollama @("pull", "nomic-embed-text") }
Ok "Ollama is running"

# ---- 4. Sources + index ------------------------------------------------------------------
if ($Setup -or -not (Test-Path "data\chroma")) {
    Step "Downloading Quran, hadith, tafsir and duas (once; a few minutes)"
    Run $py @("-m", "noor.cli", "sources", "pull", "all")
    $Setup = $true
}
if ($Setup -or $Update) {
    Step "Indexing your library and the sources (first time: can take an hour or more)"
    Run $py @("-m", "noor.cli", "ingest")
}

# ---- 5. The app (PWA) ----------------------------------------------------------------------
if ($Setup -or $Update -or -not (Test-Path "web\dist\index.html")) {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw "Node.js is not installed. Get the LTS from https://nodejs.org, then run this again." }
    Step "Building the app"
    Run npm @("--prefix", "web", "install", "--silent")
    Run npm @("--prefix", "web", "run", "build")
}

# ---- 6. Tailscale: private HTTPS for your own devices ---------------------------------
Step "Connecting Tailscale"
$ts = (Get-Command tailscale -ErrorAction SilentlyContinue).Source
if (-not $ts -and (Test-Path "$env:ProgramFiles\Tailscale\tailscale.exe")) { $ts = "$env:ProgramFiles\Tailscale\tailscale.exe" }
$phoneUrl = $null
if ($ts) {
    & $ts serve --bg $Port | Out-Null
    if ($LASTEXITCODE -eq 0) {
        $name = ((& $ts status --json | Out-String | ConvertFrom-Json).Self.DNSName).TrimEnd(".")
        $phoneUrl = "https://$name"
        Ok "Phone address: $phoneUrl"
    } else {
        Warn "tailscale serve failed. Turn on MagicDNS and HTTPS certificates in the Tailscale admin console (DNS page), then run this again."
    }
} else { Warn "Tailscale is not installed, so only this PC can use Noor. Get it from https://tailscale.com/download" }

# ---- 7. Start on sign-in (optional) -----------------------------------------------------
if ($AddToStartup) {
    $lnk = Join-Path ([Environment]::GetFolderPath("Startup")) "Noor.lnk"
    $s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
    $s.TargetPath = "powershell.exe"
    $s.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Minimized -File `"$PSCommandPath`" -NoBrowser"
    $s.WorkingDirectory = $PSScriptRoot
    $s.Save()
    Ok "Noor will start when you sign in ($lnk)"
}

# ---- 8. Run ----------------------------------------------------------------------------------
Write-Host ""
Write-Host "  Noor is starting" -ForegroundColor Cyan
Write-Host "    On this PC:   http://127.0.0.1:$Port"
if ($phoneUrl) { Write-Host "    On your phone: $phoneUrl   (Tailscale on; then Menu > Install app)" }
Write-Host "    Stop:         close this window or press Ctrl+C"
Write-Host ""
if (-not $NoBrowser) { Start-Job { Start-Sleep 4; Start-Process "http://127.0.0.1:$using:Port" } | Out-Null }
& $py -m uvicorn api.main:app --host 127.0.0.1 --port $Port
