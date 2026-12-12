param([switch]$Agy)
$ErrorActionPreference = 'Stop'
$runtime = Join-Path $env:LOCALAPPDATA 'Cain'
$env:CODEX_HOME = Join-Path $runtime 'codex'
try {
    if ($Agy) {
        Write-Host 'Cain sign-in. Follow the Google Antigravity instructions below.' -ForegroundColor Cyan
        $profile = Join-Path $runtime 'agy-profile'
        & $env:CAIN_AGY_EXE acp --login --gemini-dir $profile --disable-telemetry
    } else {
        $codex = (Get-Content -LiteralPath (Join-Path $runtime 'ready-v1.json') -Raw | ConvertFrom-Json).codex
        Write-Host 'Cain sign-in. Follow the OpenAI instructions below.' -ForegroundColor Cyan
        & $codex login --device-auth
    }
    $result = $LASTEXITCODE
    if ($result -ne 0) { Read-Host 'Sign-in was not completed. Press Enter to close' }
    exit $result
} catch { Write-Host $_.Exception.Message; Read-Host 'Press Enter to close'; exit 1 }
