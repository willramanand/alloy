param(
    [string]$OutPath = "evidence/wave4/visual_qa.json",
    [switch]$SkipBuild,
    [switch]$RequireScreenshots
)
$ErrorActionPreference = "Stop"

function Resolve-AgniExe {
    if ($env:AGNI_BIN -and (Test-Path $env:AGNI_BIN)) { return $env:AGNI_BIN }
    if ($env:LOCALAPPDATA) {
        $local = Join-Path $env:LOCALAPPDATA "agni\bin\agni.exe"
        if (Test-Path $local) { return $local }
    }
    $cmd = Get-Command agni -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    throw "Could not locate agni executable. Set AGNI_BIN or add agni to PATH."
}

$agniExe = Resolve-AgniExe
$repoRoot = Split-Path -Parent $PSScriptRoot
$mainSrc = Join-Path $repoRoot "src/main.agni"
$checkerPy = Join-Path $PSScriptRoot "check_screenshot.py"

if (-not $SkipBuild) {
    Push-Location $repoRoot
    try {
        & $agniExe build --release 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "agni build --release failed ($LASTEXITCODE)" }
    } finally {
        Pop-Location
    }
}

$exe = Join-Path $repoRoot ".agni/build/release/agni_studio.exe"
if (-not (Test-Path $exe)) {
    throw "Missing release binary at $exe"
}

function Run-Mode([string[]]$modeArgs, [string]$expectedToken) {
    $out = (& $exe @modeArgs 2>&1 | Out-String).Trim()
    $exit = $LASTEXITCODE
    $ok = ($exit -eq 0 -and $out -match [regex]::Escape($expectedToken))
    return [ordered]@{
        args = ($modeArgs -join " ")
        exit_code = $exit
        output = $out
        status = if ($ok) { "PASS" } else { "FAIL" }
    }
}

# 1. Automated E2E CLI checks
$checks = @(
    (Run-Mode @("--smoke") "AGNI_STUDIO_SMOKE: OK"),
    (Run-Mode @("--native-probe") "AGNI_STUDIO_NATIVE_D3D12_PROBE: OK"),
    (Run-Mode @("--safe-mode-probe") "AGNI_STUDIO_SAFE_MODE: OK"),
    (Run-Mode @("--import-audit") "IMPORT_AUDIT: OK")
)

# 2. Run check_screenshot.py self-test (black/white/magenta/undersized/CRC/valid IDE PNG)
$stRaw = (& python $checkerPy --self-test 2>&1 | Out-String).Trim()
$stExit = $LASTEXITCODE
$stJson = if ($stExit -eq 0) { $stRaw | ConvertFrom-Json } else { $null }

# 3. Screenshot capture QA (supports both pre-wire and post-wire `--capture-screenshot`)
$supportsCapture = (Test-Path $mainSrc) -and ((Get-Content $mainSrc -Raw) -match "--capture-screenshot")
$demoStates = @("hero_layout", "coding", "debug", "wizard", "diff_term", "light_theme")
$shotResults = @()
$shotStatus = "pending_coordinator_wire"

if ($supportsCapture) {
    $shotDir = Join-Path $repoRoot "evidence/wave4/screenshots"
    New-Item -ItemType Directory -Path $shotDir -Force | Out-Null
    $allShotsPass = $true
    foreach ($state in $demoStates) {
        $pngPath = Join-Path $shotDir "$state.png"
        if (Test-Path $pngPath) { Remove-Item -Force $pngPath }
        $capOut = (& $exe --capture-screenshot $pngPath --demo-state $state 2>&1 | Out-String).Trim()
        $capExit = $LASTEXITCODE
        if ($capExit -ne 0 -or -not (Test-Path $pngPath)) {
            $allShotsPass = $false
            $shotResults += [ordered]@{ state = $state; status = "FAIL"; capture_exit = $capExit; output = $capOut }
            continue
        }
        $themeArg = if ($state -eq "light_theme") { "light" } else { "dark" }
        $chkOut = (& python $checkerPy $pngPath --theme $themeArg 2>&1 | Out-String).Trim()
        $chkExit = $LASTEXITCODE
        $chkObj = try { $chkOut | ConvertFrom-Json } catch { $null }
        if ($chkExit -ne 0) { $allShotsPass = $false }
        $shotResults += [ordered]@{
            state = $state
            path = "evidence/wave4/screenshots/$state.png"
            capture_exit = $capExit
            checker_exit = $chkExit
            status = if ($chkExit -eq 0) { "PASS" } else { "FAIL" }
            metrics = $chkObj
        }
    }
    $shotStatus = if ($allShotsPass) { "PASS" } else { "FAIL" }
} elseif ($RequireScreenshots) {
    $shotStatus = "FAIL"
}

$cliAllPass = ($checks | Where-Object { $_.status -ne "PASS" }).Count -eq 0
$overallPass = $cliAllPass -and ($stExit -eq 0) -and ($shotStatus -in @("PASS", "pending_coordinator_wire"))

$report = [ordered]@{
    schema_version = "1.0.0"
    wave = 6
    captured_at_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    binary = ".agni/build/release/agni_studio.exe"
    binary_size_bytes = (Get-Item $exe).Length
    status = if ($overallPass) { "PASS" } else { "FAIL" }
    cli_checks = $checks
    checker_self_test = [ordered]@{
        exit_code = $stExit
        status = if ($stExit -eq 0) { "PASS" } else { "FAIL" }
        cases = if ($stJson) { $stJson.self_test_cases } else { 0 }
    }
    demo_states_expected = $demoStates
    screenshot_capture_supported = $supportsCapture
    screenshot_capture_status = $shotStatus
    screenshots = $shotResults
}

$target = if ([System.IO.Path]::IsPathRooted($OutPath)) { $OutPath } else { Join-Path $repoRoot $OutPath }
$parent = Split-Path -Parent $target
if (-not (Test-Path $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
$report | ConvertTo-Json -Depth 8 | Set-Content -Path $target -Encoding UTF8
Write-Output ($report | ConvertTo-Json -Depth 8)

if (-not $overallPass) {
    exit 1
}
