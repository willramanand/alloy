param(
    [string]$OutPath = "bench/baseline_manifest.json"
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
$lldbDap = if ($env:LLDB_DAP_BIN) { $env:LLDB_DAP_BIN } elseif ($env:ProgramFiles) { Join-Path $env:ProgramFiles "LLVM\bin\lldb-dap.exe" } else { "lldb-dap.exe" }
$repoRoot = Split-Path -Parent $PSScriptRoot
$reposRoot = if ($env:REPOS_ROOT) { $env:REPOS_ROOT } else { Split-Path -Parent $repoRoot }
$cairnDir = if ($env:CAIRN_DIR) { $env:CAIRN_DIR } else { Join-Path $reposRoot "cairn" }

function Sanitize-Path([string]$p) {
    if (-not $p) { return $null }
    $s = $p -replace [regex]::Escape($env:USERPROFILE), "<USER_HOME>"
    $s = $s -replace [regex]::Escape($reposRoot), "<REPOS_ROOT>"
    return ($s -replace "\\", "/")
}

function Get-RepoInventory([string]$path, [string]$label, [string]$role) {
    if (-not (Test-Path $path)) {
        return [ordered]@{
            id = $label
            role = $role
            path = Sanitize-Path $path
            available = $false
            status = "missing"
        }
    }
    $head = (git -C $path rev-parse HEAD 2>$null)
    $branch = (git -C $path rev-parse --abbrev-ref HEAD 2>$null)
    $dirtyCount = $null
    $dirtyStatus = "ok"
    try {
        $st = git -C $path status --porcelain 2>&1
        if ($LASTEXITCODE -eq 0) {
            $dirtyCount = @($st | Where-Object { $_ -and $_.Trim().Length -gt 0 }).Count
        } else {
            $dirtyStatus = "unavailable: $($st -join ' ')"
        }
    } catch {
        $dirtyStatus = "error"
    }
    $manifestPath = Join-Path $path "agni.toml"
    $hasManifest = Test-Path $manifestPath
    $hasLock = Test-Path (Join-Path $path "agni.lock")
    $pkgName = $null
    if ($hasManifest) {
        $m = Select-String -Path $manifestPath -Pattern '^\s*name\s*=\s*"([^"]+)"' | Select-Object -First 1
        if ($m) { $pkgName = $m.Matches[0].Groups[1].Value }
    }
    return [ordered]@{
        id = $label
        role = $role
        path = Sanitize-Path $path
        available = $true
        git_head = if ($head) { $head.Trim() } else { $null }
        git_branch = if ($branch) { $branch.Trim() } else { $null }
        dirty_count = $dirtyCount
        dirty_check_status = $dirtyStatus
        has_agni_toml = $hasManifest
        has_agni_lock = $hasLock
        package_name = $pkgName
    }
}

$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$cs = Get-CimInstance Win32_ComputerSystem | Select-Object -First 1
$os = Get-CimInstance Win32_OperatingSystem | Select-Object -First 1
$gpus = @(Get-CimInstance Win32_VideoController | ForEach-Object {
    [ordered]@{
        name = $_.Name
        driver_version = $_.DriverVersion
        resolution = if ($_.CurrentHorizontalResolution) { "$($_.CurrentHorizontalResolution)x$($_.CurrentVerticalResolution)" } else { $null }
        refresh_hz = $_.CurrentRefreshRate
    }
})

$agniVersion = (& $agniExe --version 2>&1 | Out-String).Trim()
$capsRaw = (& $agniExe capabilities --format json 2>&1 | Out-String)
$caps = $capsRaw | ConvertFrom-Json
$featureCount = ($caps.features.PSObject.Properties | Measure-Object).Count
$stableTargets = @($caps.targets | ForEach-Object {
    [ordered]@{
        name = $_.name
        triple = $_.triple
        code_generation = $_.code_generation
        native_execution = $_.native_execution
    }
})

$lldbOnPath = $null -ne (Get-Command lldb-dap.exe -ErrorAction SilentlyContinue)
$lldbExists = Test-Path $lldbDap
$lldbProbe = $null
if ($lldbExists) {
    $lldbOut = (& $lldbDap --version 2>&1 | Out-String).Trim()
    $lldbProbe = [ordered]@{
        exists = $true
        on_path = $lldbOnPath
        path = Sanitize-Path $lldbDap
        exit_code = $LASTEXITCODE
        usable = ($LASTEXITCODE -eq 0)
        note = ($lldbOut -split "`r?`n" | Select-Object -First 3) -join " | "
    }
} else {
    $lldbProbe = [ordered]@{ exists = $false; on_path = $false; usable = $false }
}

$codeVer = if (Get-Command code.cmd -ErrorAction SilentlyContinue) { ((& code.cmd --version 2>&1) | Select-Object -First 2) -join " / " } else { $null }
$zedExe = (Get-Command Zed.exe -ErrorAction SilentlyContinue).Source
$zedVer = if ($zedExe) { (& $zedExe --version 2>&1 | Out-String).Trim() } else { $null }
$nodeVer = if (Get-Command node.exe -ErrorAction SilentlyContinue) { (& node.exe --version 2>&1 | Out-String).Trim() } else { $null }
$pyVer = if (Get-Command python.exe -ErrorAction SilentlyContinue) { (& python.exe --version 2>&1 | Out-String).Trim() } else { $null }
$gitVer = if (Get-Command git.exe -ErrorAction SilentlyContinue) { (& git.exe --version 2>&1 | Out-String).Trim() } else { $null }

$repos = @(
    (Get-RepoInventory $repoRoot "agni-studio" "studio"),
    (Get-RepoInventory (Join-Path $reposRoot "kiln") "kiln" "R-consumer"),
    (Get-RepoInventory (Join-Path $reposRoot "pageweir") "pageweir" "R-consumer"),
    (Get-RepoInventory (Join-Path $reposRoot "vortex-game") "vortex-game" "R-consumer"),
    (Get-RepoInventory $cairnDir "cairn" "toolchain-and-editors-readonly"),
    (Get-RepoInventory (Join-Path $reposRoot "clynx-packages") "clynx-packages" "ui-packages-readonly")
)

$manifest = [ordered]@{
    schema_version = "1.0.0"
    captured_at_utc = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    environment_kind = "physical_windows_workstation"
    host = [ordered]@{
        os_caption = $os.Caption
        os_version = $os.Version
        os_build = $os.BuildNumber
        os_arch = $os.OSArchitecture
        cpu_name = $cpu.Name
        physical_cores = $cpu.NumberOfCores
        logical_processors = $cpu.NumberOfLogicalProcessors
        total_ram_bytes = [int64]$cs.TotalPhysicalMemory
        gpus = $gpus
        linux_reference = "lab-required (unverified locally)"
    }
    toolchain = [ordered]@{
        agni_version = $agniVersion
        agni_path = Sanitize-Path $agniExe
        capabilities_schema = $caps.schema_version
        capabilities_feature_count = $featureCount
        diagnostics_versions = @($caps.diagnostics_versions)
        sanitizers = @($caps.sanitizers)
        debug_info_modes = @($caps.debug_info)
        cache_scope = $caps.cache_scope
        targets = $stableTargets
        registry_baseline = [ordered]@{
            seam = "0.11.0"
            veyl = "0.11.0"
            rhift = "0.11.0"
            rhift_d3d12 = "0.11.0"
            loom = "0.11.0"
        }
        lldb_dap = $lldbProbe
        node = $nodeVer
        python = $pyVer
        git = $gitVer
        vscode = $codeVer
        zed = Sanitize-Path $zedVer
    }
    repositories = $repos
    benchmarks = [ordered]@{
        seed = 1729
        generator_version = "1.0.0"
        source_capture_default = $false
        overhead_budget_pct = 3.0
        repeat_agreement_pct = 5.0
        budgets = @("B01","B02","B03","B04","B05","B06","B07","B08","B09","B10","B11")
    }
}

$target = if ([System.IO.Path]::IsPathRooted($OutPath)) { $OutPath } else { Join-Path $repoRoot $OutPath }
$parent = Split-Path -Parent $target
if (-not (Test-Path $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
$manifest | ConvertTo-Json -Depth 8 | Set-Content -Path $target -Encoding UTF8
Write-Output "WROTE: $target"
