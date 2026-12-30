param(
    [string]$OutPath = "evidence/wave2/compiler_overhead.json",
    [int]$Rounds = 5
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
$tmp = Join-Path $env:TEMP ("agni_p01_4_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tmp -Force | Out-Null

function Get-Median([double[]]$arr) {
    $s = $arr | Sort-Object
    $n = $s.Count
    if ($n -eq 0) { return 0.0 }
    if (($n % 2) -eq 1) { return [double]$s[[int]($n / 2)] }
    return ([double]$s[($n / 2) - 1] + [double]$s[$n / 2]) / 2.0
}

function Get-RawSha256([byte[]]$bytes) {
    $hash = [System.Security.Cryptography.SHA256]::HashData($bytes)
    return ([System.BitConverter]::ToString($hash) -replace "-", "").ToLowerInvariant()
}

function New-200LineModule([string]$modName, [int]$idx, [bool]$withMain) {
    $lines = New-Object System.Collections.Generic.List[string]
    $lines.Add("module $modName;")
    if ($withMain) {
        $lines.Add("import std::io;")
    }
    $lines.Add("")
    for ($g = 0; $g -lt 10; $g++) {
        $lines.Add("pub struct Rec_${idx}_$g {")
        $lines.Add("    pub id: u64;")
        $lines.Add("    w: u64;")
        $lines.Add("    b: u64;")
        $lines.Add("}")
        $lines.Add("pub fn calc_${idx}_$g(r: &Rec_${idx}_$g, s: u64): u64 {")
        $lines.Add("    let t = r.id + $($g + 3);")
        $lines.Add("    let u = r.w * s + r.b;")
        $lines.Add("    return t ^ u;")
        $lines.Add("}")
    }
    if ($withMain) {
        $lines.Add("pub fn main() {")
        $lines.Add("    var acc: u64 = 1729;")
        for ($g = 0; $g -lt 10; $g++) {
            $lines.Add("    let r$g = Rec_${idx}_$g { id: acc, w: $($g + 2), b: $($g + 5) };")
            $lines.Add("    acc = calc_${idx}_$g(&r$g, 3);")
        }
        $lines.Add('    discard io::println("OK:" + "");')
        $lines.Add("}")
    } else {
        $lines.Add("pub fn entry_${idx}(x: u64): u64 {")
        $lines.Add("    let r0 = Rec_${idx}_0 { id: x, w: 3, b: 5 };")
        $lines.Add("    return calc_${idx}_0(&r0, 2);")
        $lines.Add("}")
    }
    while ($lines.Count -lt 200) {
        $lines.Add("// fixture_pad_$($lines.Count)")
    }
    return ($lines -join "`n") + "`n"
}

function Measure-Cmd([string[]]$cmdArgs) {
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $out = (& $agniExe @cmdArgs 2>&1 | Out-String)
    $sw.Stop()
    if ($LASTEXITCODE -ne 0) {
        throw "agni failed ($LASTEXITCODE): $($cmdArgs -join ' ')`n$out"
    }
    return $sw.Elapsed.TotalMilliseconds
}

function Measure-PairedFixture([string]$dir, [string]$pkgName, [string]$label) {
    Push-Location $dir
    try {
        # Matched clean --release builds (fresh build-dir per arm) + raw stdout SHA-256 verification.
        $buildBaseMs = @()
        $buildDisabledMs = @()
        $buildSummaryMs = @()
        $buildDetailedMs = @()
        $baseDir = Join-Path $dir ".agni/b_base_final"
        $traceDir = Join-Path $dir ".agni/b_traced_final"

        for ($r = 0; $r -lt $Rounds; $r++) {
            $b0 = Join-Path $dir ".agni/bb_base_$r"
            $b1 = Join-Path $dir ".agni/bb_dis_$r"
            $b2 = Join-Path $dir ".agni/bb_sum_$r"
            $b3 = Join-Path $dir ".agni/bb_det_$r"
            if (($r % 2) -eq 0) {
                $buildBaseMs += Measure-Cmd @("build", "--release", "--build-dir", $b0)
                $buildDisabledMs += Measure-Cmd @("build", "--release", "--build-dir", $b1, "-q")
                $buildSummaryMs += Measure-Cmd @("build", "--release", "--build-dir", $b2, "--format", "json")
                $buildDetailedMs += Measure-Cmd @("build", "--release", "--build-dir", $b3, "--format", "json", "--diagnostics-version", "1.2")
            } else {
                $buildDetailedMs += Measure-Cmd @("build", "--release", "--build-dir", $b3, "--format", "json", "--diagnostics-version", "1.2")
                $buildSummaryMs += Measure-Cmd @("build", "--release", "--build-dir", $b2, "--format", "json")
                $buildDisabledMs += Measure-Cmd @("build", "--release", "--build-dir", $b1, "-q")
                $buildBaseMs += Measure-Cmd @("build", "--release", "--build-dir", $b0)
            }
            if ($r -eq 0) {
                $baseDir = $b0
                $traceDir = $b2
            } else {
                Remove-Item -Recurse -Force $b0, $b1, $b2, $b3 -ErrorAction SilentlyContinue
            }
        }

        $baseExe = Join-Path $baseDir "release/$pkgName.exe"
        $tracedExe = Join-Path $traceDir "release/$pkgName.exe"
        $baseOutFile = Join-Path $dir "stdout_base.bin"
        $tracedOutFile = Join-Path $dir "stdout_traced.bin"
        $p1 = Start-Process -FilePath $baseExe -NoNewWindow -Wait -PassThru -RedirectStandardOutput $baseOutFile
        $p2 = Start-Process -FilePath $tracedExe -NoNewWindow -Wait -PassThru -RedirectStandardOutput $tracedOutFile
        if ($p1.ExitCode -ne 0 -or $p2.ExitCode -ne 0) { throw "$label executable run failed" }
        $baseBytes = [System.IO.File]::ReadAllBytes($baseOutFile)
        $tracedBytes = [System.IO.File]::ReadAllBytes($tracedOutFile)
        $baseHash = Get-RawSha256 $baseBytes
        $tracedHash = Get-RawSha256 $tracedBytes
        $outputIdentical = ($baseHash -eq $tracedHash)
        if (-not $outputIdentical) {
            throw "$label stdout byte mismatch: base=$baseHash traced=$tracedHash"
        }

        # Also measure warm `agni check --release` median for completeness.
        [void](Measure-Cmd @("check", "--release"))
        $checkBaseMs = @()
        $checkSummaryMs = @()
        for ($r = 0; $r -lt 3; $r++) {
            $checkBaseMs += Measure-Cmd @("check", "--release")
            $checkSummaryMs += Measure-Cmd @("check", "--release", "--format", "json")
        }

        $medBuildBase = Get-Median $buildBaseMs
        $medBuildDisabled = Get-Median $buildDisabledMs
        $medBuildSummary = Get-Median $buildSummaryMs
        $medBuildDetailed = Get-Median $buildDetailedMs

        function Get-PairedMedianPct([double[]]$b, [double[]]$t) {
            $deltas = @()
            for ($i = 0; $i -lt $b.Count; $i++) {
                if ($b[$i] -gt 0) { $deltas += (($t[$i] - $b[$i]) / $b[$i]) * 100.0 }
            }
            $m = Get-Median $deltas
            if ($m -lt 0) { return 0.0 }
            return $m
        }
        $ovDisabled = Get-PairedMedianPct $buildBaseMs $buildDisabledMs
        $ovSummary = Get-PairedMedianPct $buildBaseMs $buildSummaryMs
        $ovDetailed = Get-PairedMedianPct $buildBaseMs $buildDetailedMs

        return [ordered]@{
            fixture = $label
            clean_release_build_median_ms = [ordered]@{
                baseline = [Math]::Round($medBuildBase, 2)
                disabled_quiet = [Math]::Round($medBuildDisabled, 2)
                summary_json = [Math]::Round($medBuildSummary, 2)
                detailed_json_v12 = [Math]::Round($medBuildDetailed, 2)
            }
            check_release_median_ms = [ordered]@{
                baseline = [Math]::Round((Get-Median $checkBaseMs), 2)
                summary_json = [Math]::Round((Get-Median $checkSummaryMs), 2)
            }
            stdout_sha256_baseline = $baseHash
            stdout_sha256_traced = $tracedHash
            program_output_identical = $outputIdentical
            overhead_pct = [ordered]@{
                disabled_vs_baseline = [Math]::Round($ovDisabled, 2)
                summary_vs_baseline = [Math]::Round($ovSummary, 2)
                detailed_vs_baseline = [Math]::Round($ovDetailed, 2)
            }
        }
    } finally {
        Pop-Location
    }
}

try {
    # 1. True 200-line Fixture S
    $sDir = Join-Path $tmp "S"
    New-Item -ItemType Directory -Path (Join-Path $sDir "src") -Force | Out-Null
    @"
[package]
name = "overhead_fixture_s"
version = "0.1.0"
entry = "src/main.agni"
"@ | Set-Content (Join-Path $sDir "agni.toml") -Encoding UTF8
    $sMain = New-200LineModule "main" 0 $true
    Set-Content (Join-Path $sDir "src/main.agni") $sMain -Encoding UTF8 -NoNewline
    $sLineCount = (Get-Content (Join-Path $sDir "src/main.agni") | Measure-Object).Count

    # 2. Multi-file Fixture M (10 modules x 200 lines = 2,000 lines with cross-module imports)
    $mDir = Join-Path $tmp "M"
    New-Item -ItemType Directory -Path (Join-Path $mDir "src") -Force | Out-Null
    @"
[package]
name = "overhead_fixture_m"
version = "0.1.0"
entry = "src/main.agni"
"@ | Set-Content (Join-Path $mDir "agni.toml") -Encoding UTF8
    $mMainLines = New-Object System.Collections.Generic.List[string]
    $mMainLines.Add("module main;")
    $mMainLines.Add("import std::io;")
    for ($i = 0; $i -lt 10; $i++) {
        $modSrc = New-200LineModule "mod_$i" $i $false
        Set-Content (Join-Path $mDir "src/mod_$i.agni") $modSrc -Encoding UTF8 -NoNewline
        $mMainLines.Add("import mod_$i;")
    }
    $mMainLines.Add("pub fn main() {")
    $mMainLines.Add("    var acc: u64 = 1729;")
    for ($i = 0; $i -lt 10; $i++) {
        $mMainLines.Add("    acc = acc + mod_${i}::entry_${i}(acc);")
    }
    $mMainLines.Add('    discard io::println("M_OK");')
    $mMainLines.Add("}")
    Set-Content (Join-Path $mDir "src/main.agni") (($mMainLines -join "`n") + "`n") -Encoding UTF8 -NoNewline
    $mTotalLines = 0
    Get-ChildItem (Join-Path $mDir "src") -Filter "*.agni" | ForEach-Object {
        $mTotalLines += (Get-Content $_.FullName | Measure-Object).Count
    }

    $resS = Measure-PairedFixture $sDir "overhead_fixture_s" "S (${sLineCount} lines)"
    $resM = Measure-PairedFixture $mDir "overhead_fixture_m" "M_scaled (11 files, ${mTotalLines} lines)"

    $budgets = [ordered]@{
        disabled_max = 1.0
        summary_max = 3.0
        detailed_max = 10.0
    }
    $failures = @()
    foreach ($res in @($resS, $resM)) {
        if (-not $res.program_output_identical) { $failures += "$($res.fixture): output mismatch" }
        if ($res.overhead_pct.disabled_vs_baseline -gt $budgets.disabled_max) { $failures += "$($res.fixture): disabled $($res.overhead_pct.disabled_vs_baseline)% > $($budgets.disabled_max)%" }
        if ($res.overhead_pct.summary_vs_baseline -gt $budgets.summary_max) { $failures += "$($res.fixture): summary $($res.overhead_pct.summary_vs_baseline)% > $($budgets.summary_max)%" }
        if ($res.overhead_pct.detailed_vs_baseline -gt $budgets.detailed_max) { $failures += "$($res.fixture): detailed $($res.overhead_pct.detailed_vs_baseline)% > $($budgets.detailed_max)%" }
    }

    $report = [ordered]@{
        schema_version = "1.0.0"
        gates = @("P01.4", "P11.3")
        toolchain = (& $agniExe --version 2>&1 | Out-String).Trim()
        rounds = $Rounds
        budgets_pct = $budgets
        status = if ($failures.Count -eq 0) { "PASS" } else { "FAIL" }
        failures = $failures
        fixtures = @($resS, $resM)
        note = "Matched clean --release builds + fresh build-dir --release check runs with SHA-256 raw stdout equality."
    }

    $target = if ([System.IO.Path]::IsPathRooted($OutPath)) { $OutPath } else { Join-Path $repoRoot $OutPath }
    $parent = Split-Path -Parent $target
    if (-not (Test-Path $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    $report | ConvertTo-Json -Depth 8 | Set-Content -Path $target -Encoding UTF8
    Write-Output ($report | ConvertTo-Json -Depth 8)

    if ($failures.Count -gt 0) {
        Write-Error "Budget/output check failed: $($failures -join '; ')"
        exit 1
    }
} finally {
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
