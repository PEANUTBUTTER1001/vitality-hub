[CmdletBinding()]
param([switch]$Install, [switch]$Check)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$scriptFile = $PSCommandPath
Set-Location -LiteralPath $root

function Write-VitalityIcon([string]$Path) {
    Add-Type -AssemblyName System.Drawing
    $bitmap = [Drawing.Bitmap]::new(256, 256)
    $graphics = [Drawing.Graphics]::FromImage($bitmap)
    $png = [IO.MemoryStream]::new()
    try {
        $graphics.SmoothingMode = 'AntiAlias'
        $graphics.FillEllipse([Drawing.Brushes]::White, 4, 4, 248, 248)
        $graphics.ScaleTransform(5, 5)
        $graphics.TranslateTransform(5, 4)
        $leaf = [Drawing.Drawing2D.GraphicsPath]::new()
        $leaf.AddBezier(3,13,9,12,14,16,18,24)
        $leaf.AddLine(18,24,28,11)
        $leaf.AddBezier(28,11,32,6,36,8,38,12)
        $leaf.AddLine(38,12,24,34)
        $leaf.AddBezier(24,34,19,40,15,38,12,32)
        $leaf.CloseFigure()
        $graphics.FillPath([Drawing.Brushes]::SeaGreen, $leaf)
        $leaf.Reset()
        $leaf.AddBezier(3,13,15,12,18,20,18,34)
        $leaf.AddBezier(18,34,9,32,4,24,3,13)
        $graphics.FillPath([Drawing.Brushes]::YellowGreen, $leaf)
        $leaf.Dispose()
        $graphics.FillEllipse([Drawing.Brushes]::DarkOrange, 14, 2, 10, 10)
        $bitmap.Save($png, [Drawing.Imaging.ImageFormat]::Png)
        $writer = [IO.BinaryWriter]::new([IO.File]::Create($Path))
        try {
            # One 256px PNG in a Windows ICO container.
            $writer.Write([byte[]](0,0,1,0,1,0,0,0,0,0,1,0,32,0))
            $writer.Write([int]$png.Length)
            $writer.Write([int]22)
            $writer.Write($png.ToArray())
        } finally { $writer.Dispose() }
    } finally { $graphics.Dispose(); $bitmap.Dispose(); $png.Dispose() }
}

function Install-VitalityShortcut {
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    $shortcutPath = Join-Path $desktop '활력통.lnk'
    $iconPath = Join-Path $PSScriptRoot 'vitality.ico'
    $shell = New-Object -ComObject WScript.Shell
    $link = $shell.CreateShortcut($shortcutPath)
    $description = '활력통 · Vitality Hub'
    if ((Test-Path -LiteralPath $shortcutPath) -and $link.Description -ne $description) {
        throw "동일 이름의 다른 바로가기가 있습니다. 기존 파일을 확인해 주세요. $shortcutPath"
    }
    Write-VitalityIcon $iconPath
    $link.TargetPath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
    $link.Arguments = '-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $scriptFile + '"'
    $link.WorkingDirectory = $root
    $link.Description = $description
    $link.IconLocation = "$iconPath,0"
    $link.Save()
    if (!(Test-Path -LiteralPath $shortcutPath)) { throw '바로가기 저장 실패' }
    Write-Output $shortcutPath
}

function Test-VitalityReady([string]$Url) {
    try {
        $status = Invoke-RestMethod "$Url/readyz" -TimeoutSec 3
        return ($status.total -gt 0 -and $status.counts.Count -eq 4 -and $status.origin -in 'API','CSV')
    } catch { return $false }
}

function Test-DockerEngine {
    $ErrorActionPreference = 'Continue'
    docker.exe info --format '{{.ServerVersion}}' *> $null
    return ($LASTEXITCODE -eq 0)
}

try {
    if ($Install) {
        $path = Install-VitalityShortcut
        if ($Check) { Write-Output $path }
        else { (New-Object -ComObject WScript.Shell).Popup("바탕화면에 활력통 바로가기를 만들었습니다.", 3, '활력통', 64) | Out-Null }
        exit 0
    }
    $port = $env:PORT
    if (!$port -and (Test-Path -LiteralPath '.env')) {
        foreach ($line in Get-Content -LiteralPath '.env' -Encoding UTF8) {
            if ($line -match '^\s*(?:export\s+)?PORT\s*=\s*["'']?(\d+)["'']?\s*(?:#.*)?$') { $port = $Matches[1] }
        }
    }
    if (!$port) { $port = '8000' }
    $url = "http://127.0.0.1:$([int]$port)"
    if (!(Test-VitalityReady $url)) {
        if (!(Get-Command docker.exe -ErrorAction SilentlyContinue)) { throw 'Docker Desktop 설치가 필요합니다.' }
        if (!(Test-DockerEngine)) {
            $desktopExe = "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe"
            if (!(Test-Path -LiteralPath $desktopExe)) { throw 'Docker Desktop을 시작한 후 다시 실행해 주세요.' }
            Start-Process -FilePath $desktopExe -WindowStyle Hidden
            $deadline = (Get-Date).AddMinutes(2)
            while (!(Test-DockerEngine)) {
                if ((Get-Date) -gt $deadline) { throw 'Docker 엔진 시작 지연. Docker Desktop 상태를 확인해 주세요.' }
                Start-Sleep -Seconds 2
            }
        }
        docker.exe compose up -d --wait --wait-timeout 240
        if ($LASTEXITCODE -ne 0 -or !(Test-VitalityReady $url)) {
            throw "서비스 시작 실패. Docker Desktop과 포트 $port 상태를 확인해 주세요.$([Environment]::NewLine)프로젝트 폴더에서 docker compose logs --tail 30 app 으로 상세 로그를 확인할 수 있습니다."
        }
    }
    if ($Check) { Write-Output $url }
    else { Start-Process -FilePath $url }
} catch {
    if ($Check) { throw }
    (New-Object -ComObject WScript.Shell).Popup($_.Exception.Message, 0, '활력통 실행 오류', 16) | Out-Null
    exit 1
}
