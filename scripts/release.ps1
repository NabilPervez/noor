<#
  Merge a pushed sprint branch into main, but only after the full leak gate passes on this PC
  (it needs your real library, so it cannot run anywhere else).

    .\scripts\release.ps1                         # merges v2 into main and tags v2.0
    .\scripts\release.ps1 -Branch my-branch -Tag v2.1
#>
param([string]$Branch = "v2", [string]$Tag = "v2.0")
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
$py = ".venv\Scripts\python.exe"
function Run($exe, [string[]]$argv) { & $exe @argv; if ($LASTEXITCODE -ne 0) { throw "$exe $($argv -join ' ') failed" } }

Run git @("fetch", "origin")
Run git @("checkout", $Branch)
Run git @("pull", "--ff-only", "origin", $Branch)
Run $py @("-m", "pytest", "-q")
Run $py @("scripts/leak_check.py")            # exits non-zero on any leak: nothing below runs
Run git @("checkout", "main")
Run git @("pull", "--ff-only", "origin", "main")
Run git @("merge", "--no-ff", $Branch, "-m", "Merge $Branch (Noor v2)")
Run $py @("scripts/leak_check.py")
Run git @("push", "origin", "main")
Run git @("tag", "-a", $Tag, "-m", "Noor $Tag")
Run git @("push", "origin", $Tag)
Write-Host "Released $Tag to main." -ForegroundColor Green
