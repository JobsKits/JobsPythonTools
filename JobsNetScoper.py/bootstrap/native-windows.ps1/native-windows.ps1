# Native Windows bootstrap: obtain a real Python path without requiring Python itself.
#Requires -Version 5.1
[CmdletBinding()]
param([Parameter(Mandatory = $true)][string]$OutputFile)

$UvReleaseApi = 'https://api.github.com/repos/astral-sh/uv/releases/latest'
$UvReleaseRoot = 'https://github.com/astral-sh/uv/releases/download'

# Resolve the application's private cache using the current Windows user.
function Get-JobsCache {
    $base = $env:LOCALAPPDATA
    if ([string]::IsNullOrWhiteSpace($base)) { $base = [Environment]::GetFolderPath('LocalApplicationData') }
    if ([string]::IsNullOrWhiteSpace($base) -or -not [IO.Path]::IsPathRooted($base)) {
        throw '无法确定当前用户的 LOCALAPPDATA 缓存路径。'
    }
    $preferred = Join-Path $base 'JobsNetScoper'
    $legacy = Join-Path $base 'JobsNetScope' # legacy identity
    if (-not (Test-Path -LiteralPath $preferred) -and (Test-Path -LiteralPath $legacy -PathType Container)) {
        return $legacy
    }
    return $preferred
}
# Check a candidate with only standard-library code, accepting Python 3.15 as a manager host.
function Test-JobsPython {
    param([string]$Executable, [string[]]$Prefix = @())
    if (-not (Test-Path -LiteralPath $Executable -PathType Leaf)) { return $null }
    if ($Executable -match '[\\/]Microsoft[\\/]WindowsApps[\\/]') { return $null }
    # Send ASCII JSON through PowerShell 5.1's native stdout decoder.
    $probe = 'import json, sys; sys.exit(1) if sys.version_info < (3,10) else None; print(json.dumps(dict(executable=sys.executable)))'
    $previousPolicy = $ErrorActionPreference
    $previousAutoInstall = $env:PYTHON_MANAGER_AUTOMATIC_INSTALL
    try {
        $ErrorActionPreference = 'Continue'
        $env:PYTHON_MANAGER_AUTOMATIC_INSTALL = 'false'
        $lines = @(& $Executable @Prefix '-c' $probe 2>$null)
        $code = $LASTEXITCODE
        if ($code -eq 0 -and $lines.Count -eq 1) {
            $resolved = [string](ConvertFrom-Json -InputObject $lines[0]).executable
            if ([IO.Path]::IsPathRooted($resolved) -and (Test-Path -LiteralPath $resolved -PathType Leaf)) {
                return $resolved
            }
        }
    } catch { return $null } finally {
        $ErrorActionPreference = $previousPolicy
        if ($null -eq $previousAutoInstall) { Remove-Item Env:PYTHON_MANAGER_AUTOMATIC_INSTALL -ErrorAction SilentlyContinue }
        else { $env:PYTHON_MANAGER_AUTOMATIC_INSTALL = $previousAutoInstall }
    }
    return $null
}
# Inspect installed launchers, PATH, PEP 514 registration and our existing managed runtimes.
function Find-JobsPython {
    $launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($null -ne $launcher) {
        # -0p lists installed runtimes in both the legacy launcher and the newer
        # install manager. Unlike launching py with no installed runtimes it
        # cannot trigger an automatic installation before our confirmation.
        $previousPolicy = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            $installed = @(& $launcher.Source -0p 2>$null)
        } catch { $installed = @() } finally { $ErrorActionPreference = $previousPolicy }
        foreach ($line in $installed) {
            if ([string]$line -match '((?:[A-Za-z]:[\\/]|\\\\).+?\.exe)"?\s*$') {
                $found = Test-JobsPython $Matches[1]
                if ($found) { return $found }
            }
        }
    }
    foreach ($name in @('python.exe', 'python3.exe')) {
        foreach ($command in @(Get-Command $name -CommandType Application -All -ErrorAction SilentlyContinue)) {
            $found = Test-JobsPython $command.Source
            if ($found) { return $found }
        }
    }
    foreach ($registry in @('HKCU:\Software\Python\PythonCore', 'HKLM:\Software\Python\PythonCore', 'HKLM:\Software\WOW6432Node\Python\PythonCore')) {
        if (Test-Path -LiteralPath $registry) {
            foreach ($version in @(Get-ChildItem -LiteralPath $registry -ErrorAction SilentlyContinue)) {
                $install = Get-Item -LiteralPath (Join-Path $version.PSPath 'InstallPath') -ErrorAction SilentlyContinue
                if ($null -ne $install) {
                    $candidate = $install.GetValue('ExecutablePath')
                    if (-not $candidate -and $install.GetValue('')) { $candidate = Join-Path -Path ([string]($install.GetValue(''))) -ChildPath 'python.exe' }
                    if ($candidate) {
                        $found = Test-JobsPython ([string]$candidate)
                        if ($found) { return $found }
                    }
                }
            }
        }
    }
    $managed = Join-Path (Get-JobsCache) 'Python'
    if (Test-Path -LiteralPath $managed -PathType Container) {
        foreach ($folder in @(Get-ChildItem -LiteralPath $managed -Directory -ErrorAction SilentlyContinue)) {
            $found = Test-JobsPython (Join-Path $folder.FullName 'python.exe')
            if ($found) { return $found }
        }
    }
    return $null
}
# Map the native Windows architecture to an official uv release asset.
function Get-JobsUvTarget {
    $architecture = $env:PROCESSOR_ARCHITEW6432
    if (-not $architecture) { $architecture = $env:PROCESSOR_ARCHITECTURE }
    switch ($architecture.ToUpperInvariant()) {
        'AMD64' { return 'x86_64-pc-windows-msvc' }
        'ARM64' { return 'aarch64-pc-windows-msvc' }
        default { throw "自动引导暂不支持 Windows 架构：$architecture；GUI 需要受支持的 64 位平台。" }
    }
}
# Obtain one explicit authorization covering uv, compatible Python and this action's dependencies.
function Confirm-JobsInstall {
    param([string]$Cache)
    Write-Host '没有找到可启动环境体检的 Python 3.10+。'
    Write-Host '将下载 uv、兼容 Python 和本次所需 Python 依赖，仅用于 JobsNetScoper。'
    Write-Host "uv 优先复用健康版本，缺失时查询官方稳定发布；Python：3.13；目录：$Cache"
    Write-Host "uv 来源：$UvReleaseApi"
    Write-Host 'Python 来源：uv 内置的 python-build-standalone 发布清单。'
    Write-Host '不会替换系统 Python、修改 PATH / PowerShell 配置、注册 Python 或安装抓包驱动。'
    if ([Console]::IsInputRedirected) { throw '没有交互终端，不能确认安装。请在终端中重新运行此入口。' }
    Write-Host '准备上述应用环境？' -NoNewline -ForegroundColor Cyan
    Write-Host '直接回车安装' -NoNewline -ForegroundColor Green
    Write-Host ' / ' -NoNewline
    Write-Host '任意字符后回车取消：' -NoNewline -ForegroundColor Red
    $answer = [Console]::ReadLine()
    if ($null -eq $answer -or $answer.Length -ne 0) { throw '安装已取消；没有下载或修改环境。' }
}
# Refuse files and Windows reparse points where this application needs owned directories.
function Assert-JobsCache {
    param([string]$Cache)
    foreach ($folder in @($Cache, (Join-Path $Cache 'uv'), 
                           (Join-Path $Cache 'Python'), (Join-Path $Cache 'Logs'), (Join-Path $Cache 'uv-cache'))) {
        if (Test-Path -LiteralPath $folder) {
            $item = Get-Item -LiteralPath $folder -Force
            if (-not $item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                throw "缓存路径被文件或链接占用，请保留并检查：$folder"
            }
        }
    }
}
# Download with native TLS verification and report the actual HTTP/SSL/network error.
function Get-JobsAsset {
    param([string]$Url, [string]$Destination, [string]$Log)
    Write-Host "下载：$Url"
    Add-Content -LiteralPath $Log -Value "Download: $Url`nDestination: $Destination" -Encoding UTF8
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $Destination -TimeoutSec 300 -ErrorAction Stop
    } catch {
        Add-Content -LiteralPath $Log -Value $_.Exception.ToString() -Encoding UTF8
        throw "下载失败：$Url`n$($_.Exception.Message)`n完整日志：$Log；不会关闭 TLS 证书验证。"
    }
}
# Reuse a matching local uv or verify its release ZIP before copying only uv.exe.
function Get-JobsUv {
    param([string]$Cache, [string]$Log)
    $uvCache = Join-Path $Cache 'uv'
    $candidates = @()
    foreach ($item in @(Get-ChildItem -LiteralPath $uvCache -Directory -ErrorAction SilentlyContinue)) {
        if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or $item.Name -notmatch '^[0-9]+\.[0-9]+\.[0-9]+$') { continue }
        $candidates += Join-Path $item.FullName 'uv.exe'
    }
    $installed = Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($installed) { $candidates += $installed.Source }
    foreach ($candidate in $candidates) {
        if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) { continue }
        if ($candidate.StartsWith($uvCache + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase) -and
            ((Get-Item -LiteralPath $candidate -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) { continue }
        try {
            $version = & $candidate --version 2>$null
            if ($LASTEXITCODE -ne 0 -or $version -notmatch '^uv [0-9]+\.[0-9]+\.[0-9]+(?:\s|$)') { continue }
            $capabilities = (& $candidate python install --help 2>$null) -join "`n"
            if ($LASTEXITCODE -eq 0 -and $capabilities.Contains('--no-bin') -and $capabilities.Contains('--no-registry')) { return $candidate }
        } catch { Write-Host '已有 uv 无法运行，将继续核对其他候选。' }
    }
    $target = Get-JobsUvTarget
    $archiveName = "uv-$target.zip"
    $staging = Join-Path $Cache ('.native-bootstrap-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $staging | Out-Null
    try {
        $metadata = Join-Path $staging 'release.json'
        Get-JobsAsset $UvReleaseApi $metadata $Log
        if ((Get-Item -LiteralPath $metadata).Length -gt 262144) { throw '官方发布记录超过大小上限。' }
        $release = ConvertFrom-Json -InputObject (Get-Content -LiteralPath $metadata -Raw -Encoding UTF8)
        $tag = [string]$release.tag_name
        if ($tag -notmatch '^[0-9]+\.[0-9]+\.[0-9]+$' -or $release.draft -cne $false -or $release.prerelease -cne $false) { throw '官方发布记录没有有效稳定版本。' }
        $releaseUrl = "$UvReleaseRoot/$tag"
        $destination = Join-Path $uvCache $tag
        if (Test-Path -LiteralPath $destination) {
            $item = Get-Item -LiteralPath $destination -Force
            if (-not $item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw "uv 缓存路径不能是文件或链接：$destination" }
        }
        $binary = Join-Path $destination 'uv.exe'
        if (Test-Path -LiteralPath $binary) { throw "不能覆盖未通过健康检查的 uv：$binary" }
        New-Item -ItemType Directory -Path $destination -Force | Out-Null
        $archive = Join-Path $staging $archiveName
        $checksum = Join-Path $staging 'checksum.sha256'
        Get-JobsAsset "$releaseUrl/$archiveName" $archive $Log
        Get-JobsAsset "$releaseUrl/$archiveName.sha256" $checksum $Log
        $expected = ((Get-Content -LiteralPath $checksum -Raw).Trim() -split '\s+')[0].ToLowerInvariant()
        if ($expected -notmatch '^[a-f0-9]{64}$') { throw '发布方 SHA-256 文件格式错误，未解压或执行。' }
        $actual = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actual -ne $expected) { throw "SHA-256 不匹配：$archiveName；未解压或执行。" }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $zip = [IO.Compression.ZipFile]::OpenRead($archive)
        try {
            # Accept only the documented executable name, never arbitrary archive paths.
            $entries = @($zip.Entries | Where-Object { $_.FullName -eq 'uv.exe' -or $_.FullName -eq "uv-$target/uv.exe" })
            if ($entries.Count -ne 1) { throw 'uv ZIP 缺少唯一的已知 uv.exe 成员。' }
            $temporaryBinary = Join-Path $staging 'uv.exe'
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entries[0], $temporaryBinary, $false)
        } finally { $zip.Dispose() }
        $previousPolicy = $ErrorActionPreference
        try {
            $ErrorActionPreference = 'Continue'
            $output = @(& $temporaryBinary --version 2>&1)
            $code = $LASTEXITCODE
        } finally { $ErrorActionPreference = $previousPolicy }
        $output | Out-File -LiteralPath $Log -Encoding UTF8 -Append
        $version = @($output | Where-Object { $_ -is [string] })
        if ($code -ne 0 -or $version.Count -ne 1 -or $version[0] -notmatch ('^uv ' + [regex]::Escape($tag) + '(?:\s|$)')) {
            throw "uv 解包后无法运行或版本不符；日志：$Log"
        }
        $help = (& $temporaryBinary python install --help 2>$null) -join "`n"
        if ($LASTEXITCODE -ne 0 -or -not $help.Contains('--no-bin') -or -not $help.Contains('--no-registry')) {
            throw '本轮 uv 缺少私有 Python 安装需要的安全参数。'
        }
        [IO.File]::Move($temporaryBinary, $binary)
        Add-Content -LiteralPath $Log -Value "Verified uv $tag archive SHA256 $actual" -Encoding UTF8
        return $binary
    } finally {
        if (Test-Path -LiteralPath $staging) { Remove-Item -LiteralPath $staging -Recurse -Force }
    }
}
# Run uv without converting ordinary native stderr progress into a PowerShell exception.
function Invoke-JobsUvInstall {
    param([string]$Uv, [string]$Cache, [string]$Log)
    $previousPolicy = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        & $Uv python install 3.13 --no-bin --no-registry --install-dir (Join-Path $Cache 'Python') `
            --cache-dir (Join-Path $Cache 'uv-cache') --no-config 2>&1 | Out-File -LiteralPath $Log -Encoding UTF8 -Append -ErrorAction Stop
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $previousPolicy }
    if ($code -ne 0) {
        Get-Content -LiteralPath $Log -Encoding UTF8 | ForEach-Object { [Console]::Error.WriteLine($_) }
        throw "Python 下载/安装失败（退出码 $code）；日志：$Log"
    }
}
# Install Python privately and return the exact executable after an independent version check.
function Install-JobsPython {
    param([string]$Cache)
    Assert-JobsCache $Cache
    Get-JobsUvTarget | Out-Null
    Confirm-JobsInstall $Cache
    foreach ($folder in @($Cache, (Join-Path $Cache 'uv'), (Join-Path $Cache 'Python'), (Join-Path $Cache 'Logs'))) {
        New-Item -ItemType Directory -Path $folder -Force | Out-Null
    }
    $log = Join-Path $Cache ('Logs\native-bootstrap-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + "-$PID.log")
    [IO.File]::WriteAllText($log, '', (New-Object Text.UTF8Encoding($false)))
    Write-Host "环境修复日志：$log"
    $uv = Get-JobsUv $Cache $log
    Write-Host "安装独立 Python 3.13 到：$(Join-Path $Cache 'Python')"
    Invoke-JobsUvInstall $uv $Cache $log
    $previousInstall = $env:UV_PYTHON_INSTALL_DIR
    $previousEncoding = [Console]::OutputEncoding
    $previousPolicy = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        # uv writes UTF-8 to its redirected stdout, including Windows paths.
        [Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
        $env:UV_PYTHON_INSTALL_DIR = Join-Path $Cache 'Python'
        $output = @(& $uv python find 3.13 --managed-python --system --no-project --no-python-downloads --no-config 2>&1)
        $code = $LASTEXITCODE
        $output | Out-File -LiteralPath $log -Encoding UTF8 -Append -ErrorAction Stop
        $paths = @($output | Where-Object { $_ -is [string] })
        if ($code -ne 0 -or $paths.Count -ne 1) { throw "安装后未找到独立 Python；日志：$log" }
        $python = $paths[0]
    } finally {
        [Console]::OutputEncoding = $previousEncoding
        $ErrorActionPreference = $previousPolicy
        if ($null -eq $previousInstall) { Remove-Item Env:UV_PYTHON_INSTALL_DIR -ErrorAction SilentlyContinue }
        else { $env:UV_PYTHON_INSTALL_DIR = $previousInstall }
    }
    $pythonRoot = [IO.Path]::GetFullPath((Join-Path $Cache 'Python')) + [IO.Path]::DirectorySeparatorChar
    if (-not ([IO.Path]::GetFullPath($python).StartsWith($pythonRoot, [StringComparison]::OrdinalIgnoreCase))) {
        throw "uv 返回应用缓存之外的解释器：$python"
    }
    try {
        $ErrorActionPreference = 'Continue'
        & $python -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3,13) else 1)' 2>&1 |
            Out-File -LiteralPath $log -Encoding UTF8 -Append -ErrorAction Stop
        $code = $LASTEXITCODE
    } finally { $ErrorActionPreference = $previousPolicy }
    if ($code -ne 0) { throw "Python 3.13 复检失败：$python；日志：$log" }
    Write-Host "兼容 Python 已就绪：$python；继续检查本次所需依赖。"
    return @{ Python = $python; Uv = $uv; Approved = $true }
}
# Publish machine-readable handoff files only after the complete native bootstrap succeeds.
function Main {
    Set-StrictMode -Version Latest
    $ErrorActionPreference = 'Stop'
    $project = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
    $source = Join-Path $project 'JobsNetScoper\src\netscope\bootstrap.py'
    if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { throw "缺少启动模块：$source；请完整解压工程。" }
    if (-not [IO.Path]::IsPathRooted($OutputFile)) { throw '引导回执路径必须是绝对路径。' }
    foreach ($handoff in @($OutputFile, "$OutputFile.uv", "$OutputFile.approved")) {
        if (Test-Path -LiteralPath $handoff) { throw "引导回执路径已存在，未覆盖：$handoff" }
    }
    $python = Find-JobsPython
    $result = @{ Python = $python; Uv = $null; Approved = $false }
    if (-not $python) { $result = Install-JobsPython (Get-JobsCache) }
    $encoding = New-Object Text.UTF8Encoding($false)
    if ($result.Approved) {
        [IO.File]::WriteAllText("$OutputFile.uv", $result.Uv + [Environment]::NewLine, $encoding)
        [IO.File]::WriteAllText("$OutputFile.approved", 'uv-python-dependencies', $encoding)
    }
    [IO.File]::WriteAllText($OutputFile, $result.Python + [Environment]::NewLine, $encoding)
    return 0
}

try { exit (Main) } catch { [Console]::Error.WriteLine($_.Exception.Message); exit 1 }
