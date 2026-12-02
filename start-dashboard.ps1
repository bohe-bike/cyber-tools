# CYBER//HUD USB 副屏启动脚本（支持任意 Windows 电脑自动探测 python 与 adb）
#
# 功能：
#   1) 启动本机 HTTP / 采集服务（server.py）
#   2) 用 adb reverse 打通 USB 隧道（手机 127.0.0.1:8848 -> 电脑）
#   3) 配置手机插电常亮/免锁屏并在手机浏览器打开仪表盘，随后自动断线重连守护

param(
    [string]$Adb = "",
    [string]$Python = "",
    [int]$Port = 8848,
    [switch]$Landscape,
    [switch]$NoPhone,
    [switch]$NoWatch
)

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$url = "http://127.0.0.1:$Port/"

function Resolve-Tool($Explicit, $Name, $Fallbacks) {
    if ($Explicit -and (Test-Path $Explicit)) { return $Explicit }
    $cmd = Get-Command $Name -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($p in $Fallbacks) {
        if ($p -and (Test-Path $p)) { return $p }
    }
    return $Name
}

$Python = Resolve-Tool $Python "python" @(
    "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
    "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe"
)
$Adb = Resolve-Tool $Adb "adb" @(
    "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe",
    "$env:ANDROID_HOME\platform-tools\adb.exe"
)

function Test-Serving {
    try {
        $r = Invoke-WebRequest "http://127.0.0.1:$Port/api/metrics" -UseBasicParsing -TimeoutSec 2
        return ($r.StatusCode -eq 200)
    } catch {
        return $false
    }
}

# ---------- 1. 本机服务 ----------
if (-not (Test-Serving)) {
    Write-Host "[1/3] 启动采集/HTTP 服务 ($Python) ..." -ForegroundColor Cyan
    Start-Process -FilePath $Python -ArgumentList @("$root\server.py", "$Port", "0.0.0.0", "--no-tray") -WindowStyle Hidden
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Milliseconds 400
        if (Test-Serving) { break }
    }
}
if (Test-Serving) {
    Write-Host "[1/3] 服务就绪: $url" -ForegroundColor Green
} else {
    Write-Host "[1/3] 服务没起来，请检查 Python 环境或端口占用" -ForegroundColor Red
    exit 1
}

if ($NoPhone) {
    Write-Host "本机模式已启动，浏览器打开 $url 即可。"
    return
}

# ---------- 2. 手机链路 ----------
function Get-DeviceState {
    $out = (& $Adb devices 2>&1) -join "`n"
    if ($out -match '(\S+)\s+device\s*$' -or $out -match "`tdevice`r?`n" -or $out -match "\tdevice") { return 'device' }
    if ($out -match 'unauthorized') { return 'unauthorized' }
    return 'none'
}

function Connect-Phone {
    $state = Get-DeviceState
    if ($state -eq 'unauthorized') {
        Write-Host "手机未授权：请在手机上点『允许 USB 调试』" -ForegroundColor Yellow
        return $false
    }
    if ($state -ne 'device') {
        Write-Host "没找到设备，重插 USB 线或检查 USB 调试开关" -ForegroundColor Yellow
        return $false
    }

    & $Adb reverse --remove-all 2>&1 | Out-Null
    $rev = (& $Adb reverse "tcp:$Port" "tcp:$Port" 2>&1) -join ' '
    if ($rev -match 'error|cannot') {
        Write-Host "adb reverse 失败: $rev" -ForegroundColor Red
        return $false
    }

    & $Adb shell "settings put global stay_on_while_plugged_in 7" 2>&1 | Out-Null
    & $Adb shell "settings put system screen_off_timeout 2147483647" 2>&1 | Out-Null
    & $Adb shell "settings put secure lockscreen.disabled 1" 2>&1 | Out-Null
    & $Adb shell "svc power stayon usb" 2>&1 | Out-Null
    & $Adb shell "input keyevent KEYCODE_WAKEUP" 2>&1 | Out-Null

    if ($Landscape) {
        & $Adb shell "settings put system accelerometer_rotation 0" 2>&1 | Out-Null
        & $Adb shell "settings put system user_rotation 1" 2>&1 | Out-Null
    } else {
        & $Adb shell "settings put system accelerometer_rotation 1" 2>&1 | Out-Null
    }

    & $Adb shell "am start -a android.intent.action.VIEW -d '$url'" 2>&1 | Out-Null
    return $true
}

Write-Host "[2/3] 连接手机 ..." -ForegroundColor Cyan
if (-not (Connect-Phone)) {
    Write-Host "手机链路没通，先在本机浏览器打开 $url" -ForegroundColor Yellow
    if ($NoWatch) { return }
}

Write-Host "[3/3] 守护中（Ctrl+C 结束）..." -ForegroundColor Cyan
if ($NoWatch) { return }

while ($true) {
    Start-Sleep -Seconds 20
    if (Get-DeviceState -ne 'device') { continue }
    $routes = (& $Adb reverse --list 2>&1) -join "`n"
    if ($routes -notmatch "tcp:$Port") {
        Write-Host "$(Get-Date -Format HH:mm:ss) 链路断了，重建 adb reverse ..." -ForegroundColor Yellow
        & $Adb reverse "tcp:$Port" "tcp:$Port" 2>&1 | Out-Null
        & $Adb shell "am start -a android.intent.action.VIEW -d '$url'" 2>&1 | Out-Null
    }
    if (-not (Test-Serving)) {
        Write-Host "$(Get-Date -Format HH:mm:ss) 本机服务掉了，重启 ..." -ForegroundColor Yellow
        Start-Process -FilePath $Python -ArgumentList @("$root\server.py", "$Port", "0.0.0.0", "--no-tray") -WindowStyle Hidden
        Start-Sleep -Seconds 2
    }
}
