param([switch]$Repair, [switch]$Account, [switch]$Doctor, [switch]$SetupWindow,
      [ValidateSet('agy','codex')][string]$ProviderOverride)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$appRoot = $PSScriptRoot
$runtime = [IO.Path]::GetFullPath((Join-Path $env:LOCALAPPDATA 'Cain'))
$setupLock = $null
$env:CODEX_HOME = Join-Path $runtime 'codex'
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = '1'
$env:HF_HUB_DISABLE_TELEMETRY = '1'
$env:PYTHONUTF8 = '1'
# Keep unrelated packages on the desktop's Python path out of Cain's private environment.
Remove-Item Env:PYTHONPATH,Env:PYTHONHOME -ErrorAction SilentlyContinue
$python = Join-Path $runtime 'venv\Scripts\python.exe'
$nodeRoot = Join-Path $runtime 'node'
$toolsRoot = Join-Path $runtime 'tools'
$codex = Join-Path $toolsRoot 'node_modules\@openai\codex\node_modules\@openai\codex-win32-x64\vendor\x86_64-pc-windows-msvc\bin\codex.exe'
$env:CAIN_CODEX_EXE = $codex
$marker = Join-Path $runtime 'ready-v1.json'
$provider = 'agy'
$preferences = Join-Path $runtime 'preferences.json'
if (Test-Path -LiteralPath $preferences) {
    try {
        if ((Get-Content -LiteralPath $preferences -Raw | ConvertFrom-Json).provider -eq 'codex') { $provider = 'codex' }
    } catch { }
}
if ($ProviderOverride) { $provider = $ProviderOverride }
$agy = Join-Path $toolsRoot 'agy\agy.exe'
$installedAgy = Join-Path $env:LOCALAPPDATA 'agy\bin\agy.exe'
if ((-not (Test-Path -LiteralPath $agy)) -and (Test-Path -LiteralPath $installedAgy)) { $agy = $installedAgy }
$env:CAIN_AGY_EXE = $agy
if (Test-Path -LiteralPath $marker) {
    try {
        $savedCodex = (Get-Content -LiteralPath $marker -Raw | ConvertFrom-Json).codex
        if ($savedCodex -and (Test-Path -LiteralPath $savedCodex)) { $codex = $savedCodex; $env:CAIN_CODEX_EXE = $codex }
    } catch { }
}

function Say([string]$message) { Write-Host "`n  $message" -ForegroundColor Cyan }
function Checked([string]$program, [string[]]$arguments) {
    & $program @arguments
    if ($LASTEXITCODE -ne 0) { throw "A setup step failed (exit $LASTEXITCODE). Run Cain again to retry." }
}
function Download([string]$url, [string]$path) {
    for ($attempt = 0; $attempt -lt 3; $attempt++) {
        try { Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $path -TimeoutSec 180; return }
        catch { if ($attempt -eq 2) { throw }; Start-Sleep -Seconds 2 }
    }
}
function InstallAgy([string]$downloads) {
    $manifestUrl = 'https://antigravity-cli-auto-updater-974169037036.us-central1.run.app/manifests/windows_amd64.json'
    $release = Invoke-RestMethod -Uri $manifestUrl -TimeoutSec 60
    if ($release.url -notmatch '^https://' -or $release.sha512 -notmatch '^[0-9a-f]{128}$') {
        throw 'The Antigravity release manifest did not contain a verified Windows package.'
    }
    $candidate = Join-Path $downloads 'agy.exe'
    Download $release.url $candidate
    if ((Get-FileHash -LiteralPath $candidate -Algorithm SHA512).Hash -ne $release.sha512) {
        throw 'The Antigravity download failed its SHA-512 check.'
    }
    $signature = Get-AuthenticodeSignature -LiteralPath $candidate
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch '(^|,\s*)CN=Google LLC(,|$)') {
        throw 'The Antigravity executable did not have a valid Google signature.'
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $agy) | Out-Null
    [IO.File]::Move($candidate, $agy)
}
function InstallPrivatePython([string]$destination, [string]$downloads) {
    # The official install-manager archive is independent of Windows Installer
    # registrations. The full archive includes Tcl/Tk, venv and ensurepip.
    $index = Invoke-RestMethod 'https://www.python.org/ftp/python/index-windows.json' -TimeoutSec 60
    $release = $index.versions | Where-Object { $_.id -eq 'pythoncore-3.13-64' } | Select-Object -First 1
    if (-not $release -or $release.'sort-version' -notmatch '^3\.13\.\d+$' -or
        $release.hash.sha256 -notmatch '^[0-9a-f]{64}$') {
        throw 'Python.org did not list a verified 64-bit Python 3.13 runtime. Open Cain again to retry.'
    }
    $version = $release.'sort-version'
    $filename = "python-$version-amd64.zip"
    $url = "https://www.python.org/ftp/python/$version/$filename"
    if ($release.url -cne $url) { throw 'The Python download address did not match the official release.' }
    $archive = Join-Path $downloads $filename
    if (-not (Test-Path -LiteralPath $archive -PathType Leaf) -or
        (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $release.hash.sha256) {
        Download $url $archive
    }
    if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $release.hash.sha256) {
        throw 'The Python download failed its SHA-256 check. Open Cain again to retry.'
    }

    $stage = [IO.Path]::GetFullPath((Join-Path $runtime ('python-stage-' + [guid]::NewGuid().ToString('N'))))
    if ([IO.Path]::GetDirectoryName($stage) -ne $runtime -or
        [IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($destination)) -ne $runtime) {
        throw 'The Python setup path is outside the Cain runtime folder.'
    }
    New-Item -ItemType Directory -Path $stage | Out-Null
    try {
        Expand-Archive -LiteralPath $archive -DestinationPath $stage
        $stagedPython = Join-Path $stage 'python.exe'
        if (-not (Test-Path -LiteralPath $stagedPython -PathType Leaf) -or
            -not (Test-Path -LiteralPath (Join-Path $stage 'pythonw.exe') -PathType Leaf)) {
            throw 'The Python archive did not contain the expected Windows runtime.'
        }
        Checked $stagedPython @('-I','-B','-c','import ensurepip, tkinter, venv; tkinter.Tcl()')
        [IO.Directory]::Move($stage, $destination)
    } finally {
        if (Test-Path -LiteralPath $stage -PathType Container) {
            Remove-Item -LiteralPath $stage -Recurse -Force
        }
    }
}
function LoggedIn {
    # Native stderr from an unsigned-in CLI must not skip the sign-in UI under
    # Windows PowerShell's ErrorActionPreference=Stop.
    $before = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        if ($provider -eq 'agy') { & $python -m cain.agy 2>$null | Out-Null }
        else { & $codex login status 2>$null | Out-Null }
        return ($LASTEXITCODE -eq 0)
    }
    finally { $ErrorActionPreference = $before }
}
function Shortcut {
    $shell = New-Object -ComObject WScript.Shell
    $desktop = [Environment]::GetFolderPath('Desktop')
    $linkPath = Join-Path $desktop 'Cain.lnk'
    $desktopExe = Join-Path $desktop 'Cain.exe'
    $target = Join-Path $appRoot 'Cain.exe'
    if ((Test-Path -LiteralPath $desktopExe -PathType Leaf) -and
        ((Get-FileHash -LiteralPath $desktopExe).Hash -eq (Get-FileHash -LiteralPath $target).Hash)) {
        if (-not (Test-Path -LiteralPath $linkPath)) { return }
        $target = $desktopExe
    }
    $link = $shell.CreateShortcut($linkPath)
    $link.TargetPath = $target
    $link.Arguments = ''
    $link.WorkingDirectory = Split-Path -Parent $target
    $link.IconLocation = $target + ',0'
    $link.Description = 'Cain - Read and understand your game'
    $link.Save()
}
function AccountWindow {
    Add-Type -AssemblyName System.Windows.Forms
    $form = New-Object Windows.Forms.Form
    $form.Text = 'Cain account'
    $form.Size = New-Object Drawing.Size(440, 250)
    $form.StartPosition = 'CenterScreen'
    $form.TopMost = $true
    $label = New-Object Windows.Forms.Label
    $label.Text = 'Sign in for your demo, or sign out before handing Cain to someone else. Each person signs in with their own account.'
    $label.SetBounds(20, 15, 390, 65)
    $form.Controls.Add($label)
    $login = New-Object Windows.Forms.Button
    $login.Text = 'Sign in'
    $login.SetBounds(20, 95, 180, 45)
    $login.Add_Click({ $form.Tag = 'login'; $form.Close() })
    $form.Controls.Add($login)
    $logout = New-Object Windows.Forms.Button
    $logout.Text = 'Sign out'
    $logout.SetBounds(220, 95, 180, 45)
    $logout.Add_Click({ $form.Tag = 'logout'; $form.Close() })
    $form.Controls.Add($logout)
    [void]$form.ShowDialog()
    if ($form.Tag -eq 'logout') {
        if ($provider -eq 'agy') { Checked $python @('-m','cain.agy','--logout') }
        else { Checked $codex @('logout') }
        [void][Windows.Forms.MessageBox]::Show('Cain is signed out.','Cain')
    } elseif ($form.Tag -eq 'login') { LoginWindow }
}
function LoginWindow {
    # A real visible terminal is necessary for the interactive device-code
    # sign-in. Credentials are handled by Codex and never copied or printed here.
    $service = if ($provider -eq 'agy') { 'Google Antigravity' } else { 'OpenAI' }
    Say "Sign in to $service in the window that opens. Close it when finished."
    $authScript = Join-Path $appRoot 'sign-in.ps1'
    $arguments = '-NoProfile -ExecutionPolicy Bypass -File "' + $authScript + '"'
    if ($provider -eq 'agy') { $arguments += ' -Agy' }
    $process = Start-Process powershell.exe -ArgumentList $arguments -PassThru -Wait
    if ($process.ExitCode -ne 0) { throw 'Sign-in was not completed. Open Cain again when you are ready.' }
}

try {
    if (-not [Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -eq 'ARM64') {
        throw 'This first release needs 64-bit Intel/AMD Windows 10 or 11.'
    }
    Set-Location -LiteralPath $appRoot
    if ($Doctor) {
        Write-Host 'Cain readiness (no game or account secrets are read)'
        $providerExe = if ($provider -eq 'agy') { $agy } else { $codex }
        foreach ($file in @($python, $providerExe, $marker)) { Write-Host ((Test-Path -LiteralPath $file).ToString() + '  ' + $file) }
        if (Test-Path -LiteralPath $python) { Checked $python @('-m','cain.doctor',$provider) }
        if ((Test-Path -LiteralPath $providerExe) -and (Test-Path -LiteralPath $python)) {
            Write-Host ('Provider signed in: ' + (LoggedIn))
        }
        exit 0
    }
    New-Item -ItemType Directory -Force -Path $runtime,$env:CODEX_HOME | Out-Null
    $fingerprint = (Get-FileHash -LiteralPath (Join-Path $appRoot 'requirements.txt') -Algorithm SHA256).Hash
    $ready = $false
    if (Test-Path -LiteralPath $marker) {
        try { $ready = ((Get-Content -LiteralPath $marker -Raw | ConvertFrom-Json).requirements -eq $fingerprint) }
        catch { $ready = $false }
    }
    $ready = $ready -and (Test-Path -LiteralPath $python -PathType Leaf)
    $providerExe = if ($provider -eq 'agy') { $agy } else { $codex }
    if ($Repair -or -not $ready -or -not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $providerExe)) {
        if (-not $SetupWindow) {
            # First use has a visible progress window. Normal launches remain
            # quiet. This helper is intentionally interactive setup UI.
            $setupArgs = '-NoProfile -ExecutionPolicy Bypass -File "' + (Join-Path $appRoot 'launch.ps1') + '" -SetupWindow'
            if ($Repair) { $setupArgs += ' -Repair' }
            if ($Account) { $setupArgs += ' -Account' }
            if ($ProviderOverride) { $setupArgs += ' -ProviderOverride ' + $ProviderOverride }
            $setupProcess = Start-Process powershell.exe -ArgumentList $setupArgs -Wait -PassThru
            exit $setupProcess.ExitCode
        }
        $Host.UI.RawUI.WindowTitle = 'Cain - preparing your assistant'
        $setupLock = [IO.File]::Open((Join-Path $runtime 'setup.lock'),[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
        Say 'Preparing Cain automatically. First-time downloads may take several minutes.'
        $downloads = Join-Path $runtime 'downloads'
        New-Item -ItemType Directory -Force -Path $downloads | Out-Null
        if (-not (Test-Path -LiteralPath $python)) {
            $basePython = Join-Path $runtime 'python\python.exe'
            if (-not (Test-Path -LiteralPath $basePython -PathType Leaf)) {
                $pythonTarget = Join-Path $runtime 'python-3.13'
                $basePython = Join-Path $pythonTarget 'python.exe'
                if (-not (Test-Path -LiteralPath $basePython -PathType Leaf)) {
                    Say 'Preparing private Python.'
                    InstallPrivatePython $pythonTarget $downloads
                }
            }
            Checked $basePython @('-m','venv',(Join-Path $runtime 'venv'))
        }
        if ($Repair -or -not $ready) {
            Say 'Preparing reading and speech components.'
            Checked $python @('-m','pip','install','--disable-pip-version-check','--timeout','90','--retries','3','-r',(Join-Path $appRoot 'requirements.txt'))
        }
        if ($provider -eq 'agy' -and -not (Test-Path -LiteralPath $agy -PathType Leaf)) {
            Say 'Installing Google Antigravity.'
            InstallAgy $downloads
        }
        if ($provider -eq 'codex') {
        if (-not (Test-Path -LiteralPath (Join-Path $nodeRoot 'node.exe'))) {
            Say 'Preparing the Codex runtime.'
            $releases = Invoke-RestMethod 'https://nodejs.org/dist/index.json' -TimeoutSec 60
            $release = $releases | Where-Object { $_.version -match '^v24\.' -and $_.lts -and $_.files -contains 'win-x64-zip' } | Select-Object -First 1
            if (-not $release) { throw 'The Node.js download is unavailable. Please retry later.' }
            $version = $release.version
            $filename = "node-$version-win-x64.zip"
            $zip = Join-Path $downloads $filename
            Download "https://nodejs.org/dist/$version/$filename" $zip
            $checksums = (Invoke-WebRequest -UseBasicParsing "https://nodejs.org/dist/$version/SHASUMS256.txt" -TimeoutSec 60).Content
            $match = [regex]::Match($checksums, '(?m)^([a-f0-9]{64})\s+' + [regex]::Escape($filename) + '\r?$')
            if (-not $match.Success -or (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant() -ne $match.Groups[1].Value) { throw 'The Node.js download failed verification.' }
            Expand-Archive -LiteralPath $zip -DestinationPath $downloads -Force
            New-Item -ItemType Directory -Force -Path $nodeRoot | Out-Null
            Copy-Item -Path (Join-Path $downloads "node-$version-win-x64\*") -Destination $nodeRoot -Recurse -Force
        }
        $env:PATH = $nodeRoot + ';' + $env:PATH
        Say 'Installing Codex.'
        Checked (Join-Path $nodeRoot 'node.exe') @((Join-Path $nodeRoot 'node_modules\npm\bin\npm-cli.js'),'install','--prefix',$toolsRoot,'--no-audit','--no-fund','@openai/codex@0.167.2')
        if (-not (Test-Path -LiteralPath $codex)) {
            $alternate = Join-Path $toolsRoot 'node_modules\@openai\codex-win32-x64\vendor\x86_64-pc-windows-msvc\bin\codex.exe'
            if (Test-Path -LiteralPath $alternate) { $codex = $alternate; $env:CAIN_CODEX_EXE = $codex }
            else { throw 'The Codex executable was not installed. Run SETUP to retry.' }
        }
        }
        if ($Repair -or -not $ready) {
            Say 'Preparing local speech recognition. This download happens once.'
            Checked $python @('-m','cain.hearing','--warm')
        }
        Checked $python @('-m','cain.doctor',$provider)
        @{ requirements=$fingerprint; codex=$codex } | ConvertTo-Json | Set-Content -LiteralPath $marker -Encoding UTF8
        $setupLock.Dispose()
        $setupLock = $null
    } else {
        $codex = (Get-Content -LiteralPath $marker -Raw | ConvertFrom-Json).codex
        $env:CAIN_CODEX_EXE = $codex
    }
    Shortcut
    if ($Account) { AccountWindow; exit 0 }
    if (-not (LoggedIn)) {
        LoginWindow
        if (-not (LoggedIn)) { throw 'Cain still needs sign-in for the selected provider. Open SIGN_IN when ready.' }
    }
    Say 'Opening Cain.'
    $pythonw = Join-Path (Split-Path $python) 'pythonw.exe'
    Start-Process -FilePath $pythonw -ArgumentList ('"' + (Join-Path $appRoot 'run.py') + '"') -WorkingDirectory $appRoot -WindowStyle Hidden
} catch {
    if ($null -ne $setupLock) { $setupLock.Dispose() }
    Write-Host $_.Exception.Message -ForegroundColor Red
    Add-Type -AssemblyName System.Windows.Forms
    [void][Windows.Forms.MessageBox]::Show($_.Exception.Message + "`n`nOpen Cain again to retry. Your completed setup steps are kept.",'Cain needs a hand')
    exit 1
}
