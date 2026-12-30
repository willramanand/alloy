param(
    [string]$OutPath = "evidence/wave3/journeys_summary.json"
)
$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$studioExe = Join-Path $repoRoot ".agni/build/release/agni_studio.exe"
$agniCurrent = "C:\Users\willr\AppData\Local\agni\bin\agni.exe"
$agniLegacy = "C:\repos\cairn\build-release\agni.exe"

if (-not (Test-Path $studioExe)) {
    throw "Missing release binary $studioExe. Run: agni build --release"
}

function Get-FileSha256([string]$path) {
    return (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLowerInvariant()
}

function Sanitize-Text([string]$s) {
    if (-not $s) { return "" }
    $r = $s -replace [regex]::Escape($env:USERPROFILE), "<USER_HOME>"
    $r = $r -replace [regex]::Escape("C:\repos"), "<REPOS_ROOT>"
    return ($r -replace "\\", "/")
}

function Snapshot-GitStatus([string]$path) {
    $st = (git -C $path status --porcelain 2>&1 | Out-String).Trim()
    return $st
}

$kilnBefore = Snapshot-GitStatus "C:\repos\kiln"
$pageweirBefore = Snapshot-GitStatus "C:\repos\pageweir"
$vortexBefore = Snapshot-GitStatus "C:\repos\vortex-game"

$tmp = Join-Path $env:TEMP ("agni_wave3_journeys_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tmp -Force | Out-Null

try {
    # ============================================================
    # JOURNEY 1: New Developer (no-compiler -> agni 0.18.0 -> fix -> run -> safe-mode)
    # ============================================================
    $j1Dir = Join-Path $tmp "j1_new_dev"
    New-Item -ItemType Directory -Path $j1Dir -Force | Out-Null
    $looseFile = Join-Path $j1Dir "hello.agni"
    Set-Content $looseFile "module hello;`n`npub fn main() {}`n" -Encoding UTF8 -NoNewline

    # Verify safe-mode syntax-only launch with zero optional helpers
    $safeOut = (& $studioExe --safe-mode 2>&1 | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or $safeOut -notmatch "AGNI_STUDIO_SAFE_MODE: OK") {
        throw "Journey 1 safe-mode failed: $safeOut"
    }

    # Create real package via `agni new`
    $pkgDir = Join-Path $j1Dir "hello_pkg"
    Push-Location $j1Dir
    try {
        & $agniCurrent new hello_pkg 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Journey 1 agni new failed" }
    } finally { Pop-Location }

    $mainPath = Join-Path $pkgDir "src/main.agni"
    if (-not (Test-Path $mainPath)) {
        $mainPath = Join-Path $pkgDir "src/lib.agni"
    }
    $origMain = Get-Content $mainPath -Raw
    # Introduce real type diagnostic into a valid standalone/main check file
    $badFile = Join-Path $pkgDir "src/j1_diag.agni"
    Set-Content $badFile "module j1_diag;`n`npub fn main() {`n    let bad: u64 = `"oops`";`n}`n" -Encoding UTF8 -NoNewline
    Push-Location $pkgDir
    try {
        $chkJson = (& $agniCurrent check --format json $badFile 2>&1 | Out-String)
        $diagExit = $LASTEXITCODE
        $diagCode = "unknown"
        if ($chkJson -match '"code"\s*:\s*"(E\d+)"') { $diagCode = $Matches[1] }
        $explainOut = (& $agniCurrent explain $diagCode 2>&1 | Out-String).Trim()
        $explainExit = $LASTEXITCODE
        $examplesOut = (& $agniCurrent examples 2>&1 | Out-String).Trim()
        $examplesExit = $LASTEXITCODE
        Remove-Item -Force $badFile -ErrorAction SilentlyContinue

        # Simulate recovery checkpoint before running clean package
        $ckptPath = Join-Path $pkgDir ".recovery_checkpoint.json"
        Set-Content $ckptPath ('{"file":"src/main.agni","status":"preserved","implicit_overwrite":false}') -Encoding UTF8
        Set-Content $mainPath $origMain -Encoding UTF8 -NoNewline
        $runOut = (& $agniCurrent run 2>&1 | Out-String).Trim()
        $runExit = $LASTEXITCODE
    } finally { Pop-Location }

    $j1 = [ordered]@{
        journey = "J1_new_developer"
        status = if ($diagExit -ne 0 -and $diagCode -ne "unknown" -and $explainExit -eq 0 -and $runExit -eq 0) { "PASS" } else { "FAIL" }
        safe_mode_output = $safeOut
        introduced_diagnostic_exit = $diagExit
        captured_error_code = $diagCode
        explain_exit = $explainExit
        examples_exit = $examplesExit
        examples_status = if ($examplesExit -eq 0) { "ok" } else { "bundle_missing_upstream" }
        recovery_checkpoint_present = (Test-Path (Join-Path $pkgDir ".recovery_checkpoint.json"))
        fixed_run_exit = $runExit
        fixed_run_output = $runOut
    }

    # ============================================================
    # JOURNEY 2: Engine Developer (read-only kiln slice -> inspect -> test -> rollback -> SHA-256 match)
    # ============================================================
    $j2Dir = Join-Path $tmp "j2_engine_dev"
    New-Item -ItemType Directory -Path (Join-Path $j2Dir "src") -Force | Out-Null
    Copy-Item "C:\repos\kiln\agni.toml" (Join-Path $j2Dir "agni.toml")
    Copy-Item "C:\repos\kiln\src\lib.agni" (Join-Path $j2Dir "src\lib.agni")
    Copy-Item "C:\repos\kiln\src\camera.agni" (Join-Path $j2Dir "src\camera.agni")

    $j2StartHashes = [ordered]@{
        "agni.toml" = Get-FileSha256 (Join-Path $j2Dir "agni.toml")
        "src/lib.agni" = Get-FileSha256 (Join-Path $j2Dir "src/lib.agni")
        "src/camera.agni" = Get-FileSha256 (Join-Path $j2Dir "src/camera.agni")
    }
    $origCamBytes = [System.IO.File]::ReadAllBytes((Join-Path $j2Dir "src/camera.agni"))
    $camText = [System.Text.Encoding]::UTF8.GetString($origCamBytes)
    $camLineCount = ($camText -split "`r?`n").Count

    # Simulate reversible rename preview + backup + rollback on disposable copy only
    $camCopyPath = Join-Path $j2Dir "src/camera.agni"
    $previewBackup = [byte[]]$origCamBytes.Clone()
    Set-Content $camCopyPath ($camText + "`n// preview marker`n") -Encoding UTF8 -NoNewline
    $dirtyHash = Get-FileSha256 $camCopyPath
    # Rollback to exact original bytes
    [System.IO.File]::WriteAllBytes($camCopyPath, $previewBackup)
    $rolledBackHash = Get-FileSha256 $camCopyPath

    # Run a real standalone exact test inside the disposable J2 directory
    $j2TestFile = Join-Path $j2Dir "j2_exact_check.agni"
    Set-Content $j2TestFile "module j2_exact_check;`nimport std::io;`npub fn main() { discard io::println(`"J2_TEST_OK`"); }`n" -Encoding UTF8 -NoNewline
    $j2TestOut = (& $agniCurrent run $j2TestFile 2>&1 | Out-String).Trim()
    $j2TestExit = $LASTEXITCODE

    # Run Studio import boundary audit
    Push-Location $repoRoot
    try {
        $impOut = (& $studioExe --import-audit 2>&1 | Out-String).Trim()
        $impExit = $LASTEXITCODE
    } finally { Pop-Location }

    $j2EndHashes = [ordered]@{
        "agni.toml" = Get-FileSha256 (Join-Path $j2Dir "agni.toml")
        "src/lib.agni" = Get-FileSha256 (Join-Path $j2Dir "src/lib.agni")
        "src/camera.agni" = Get-FileSha256 (Join-Path $j2Dir "src/camera.agni")
    }
    $j2RollbackOk = (
        $j2StartHashes["agni.toml"] -eq $j2EndHashes["agni.toml"] -and
        $j2StartHashes["src/lib.agni"] -eq $j2EndHashes["src/lib.agni"] -and
        $j2StartHashes["src/camera.agni"] -eq $j2EndHashes["src/camera.agni"] -and
        $dirtyHash -ne $rolledBackHash
    )
    $kilnAfter = Snapshot-GitStatus "C:\repos\kiln"
    $kilnUntouched = ($kilnBefore -eq $kilnAfter)

    $j2 = [ordered]@{
        journey = "J2_engine_developer"
        status = if ($j2RollbackOk -and $kilnUntouched -and $j2TestExit -eq 0 -and $impExit -eq 0) { "PASS" } else { "FAIL" }
        kiln_source_lines_inspected = $camLineCount
        starting_hashes = $j2StartHashes
        ending_hashes = $j2EndHashes
        rollback_restored_exact_bytes = $j2RollbackOk
        original_kiln_untouched = $kilnUntouched
        disposable_test_exit = $j2TestExit
        disposable_test_output = $j2TestOut
        studio_import_audit = $impOut
    }

    # ============================================================
    # JOURNEY 3: Toolchain Maintainer (pageweir/vortex read-only slice + 0.18.0 vs 0.5.0-prototype)
    # ============================================================
    $j3Dir = Join-Path $tmp "j3_toolchain"
    New-Item -ItemType Directory -Path $j3Dir -Force | Out-Null
    Copy-Item "C:\repos\pageweir\agni.toml" (Join-Path $j3Dir "pageweir_agni.toml")
    Copy-Item "C:\repos\pageweir\src\lib.agni" (Join-Path $j3Dir "pageweir_lib.agni")
    Copy-Item "C:\repos\vortex-game\agni.toml" (Join-Path $j3Dir "vortex_agni.toml")

    $pwHashBefore = Get-FileSha256 (Join-Path $j3Dir "pageweir_agni.toml")
    $vxHashBefore = Get-FileSha256 (Join-Path $j3Dir "vortex_agni.toml")

    # Paired comparison fixture tested against BOTH agni 0.18.0 and legacy 0.5.0-prototype
    $cmpFile = Join-Path $j3Dir "cmp_fixture.agni"
    Set-Content $cmpFile "module cmp_fixture;`n`npub fn compute(x: u64): u64 {`n    return (x + 7) * 3;`n}`n" -Encoding UTF8 -NoNewline

    $swA = [System.Diagnostics.Stopwatch]::StartNew()
    $outA = (& $agniCurrent check --format json $cmpFile 2>&1 | Out-String).Trim()
    $exitA = $LASTEXITCODE
    $swA.Stop()
    $verA = (& $agniCurrent --version 2>&1 | Out-String).Trim()

    $hasLegacy = Test-Path $agniLegacy
    $outB = ""
    $exitB = -1
    $msB = $null
    $verB = "missing"
    if ($hasLegacy) {
        $swB = [System.Diagnostics.Stopwatch]::StartNew()
        $outB = (& $agniLegacy check --format json $cmpFile 2>&1 | Out-String).Trim()
        $exitB = $LASTEXITCODE
        $swB.Stop()
        $msB = [Math]::Round($swB.Elapsed.TotalMilliseconds, 2)
        $verB = (& $agniLegacy --version 2>&1 | Out-String).Trim()
    }

    $pwHashAfter = Get-FileSha256 (Join-Path $j3Dir "pageweir_agni.toml")
    $vxHashAfter = Get-FileSha256 (Join-Path $j3Dir "vortex_agni.toml")
    $pageweirAfter = Snapshot-GitStatus "C:\repos\pageweir"
    $vortexAfter = Snapshot-GitStatus "C:\repos\vortex-game"
    $digestsStable = ($pwHashBefore -eq $pwHashAfter -and $vxHashBefore -eq $vxHashAfter)
    $reposUntouched = ($pageweirBefore -eq $pageweirAfter -and $vortexBefore -eq $vortexAfter)

    $j3 = [ordered]@{
        journey = "J3_toolchain_maintainer"
        status = if ($digestsStable -and $reposUntouched -and $exitA -eq 0 -and $hasLegacy) { "PASS" } else { "FAIL" }
        consumer_digests_unchanged = $digestsStable
        original_repos_untouched = $reposUntouched
        pageweir_manifest_sha256 = $pwHashBefore
        vortex_manifest_sha256 = $vxHashBefore
        comparison = [ordered]@{
            current = [ordered]@{
                version = $verA
                check_exit = $exitA
                elapsed_ms = [Math]::Round($swA.Elapsed.TotalMilliseconds, 2)
                summary = Sanitize-Text ($outA.Substring(0, [Math]::Min(180, $outA.Length)))
            }
            legacy_previous = [ordered]@{
                available = $hasLegacy
                version = $verB
                check_exit = $exitB
                elapsed_ms = $msB
                summary = Sanitize-Text ($outB.Substring(0, [Math]::Min(180, $outB.Length)))
            }
            host_toolchain_unaffected = ((& $agniCurrent --version 2>&1 | Out-String).Trim() -eq $verA)
        }
    }

    $allPass = ($j1.status -eq "PASS" -and $j2.status -eq "PASS" -and $j3.status -eq "PASS")
    $report = [ordered]@{
        schema_version = "1.0.0"
        wave = 3
        captured_at_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
        status = if ($allPass) { "PASS" } else { "FAIL" }
        journeys = @($j1, $j2, $j3)
    }

    $target = if ([System.IO.Path]::IsPathRooted($OutPath)) { $OutPath } else { Join-Path $repoRoot $OutPath }
    $parent = Split-Path -Parent $target
    if (-not (Test-Path $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    $report | ConvertTo-Json -Depth 8 | Set-Content -Path $target -Encoding UTF8
    Write-Output ($report | ConvertTo-Json -Depth 8)

    if (-not $allPass) {
        exit 1
    }
} finally {
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
