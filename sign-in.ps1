$ErrorActionPreference = 'Stop'
$runtime = Join-Path $env:LOCALAPPDATA 'Cain'
$env:CODEX_HOME = Join-Path $runtime 'codex'
try {
    $codex = (Get-Content -LiteralPath (Join-Path $runtime 'ready-v1.json') -Raw | ConvertFrom-Json).codex
    Write-Host 'Cain sign-in. Follow the OpenAI instructions below.' -ForegroundColor Cyan
    & $codex login --device-auth
    $result = $LASTEXITCODE
    if ($result -ne 0) { Read-Host 'Sign-in was not completed. Press Enter to close' }
    exit $result
} catch { Write-Host $_.Exception.Message; Read-Host 'Press Enter to close'; exit 1 }
