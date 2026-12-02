# 停掉 USB 副屏：恢复手机原息屏 / 锁屏设置，撤掉 adb reverse，关闭本机服务
param(
    [string]$Adb = "",
    [int]$Port = 8848
)

$root = Split-Path -Parent $MyInvocation.MyCommand.Path

if (-not $Adb) {
    $cmd = Get-Command "adb" -ErrorAction SilentlyContinue
    if ($cmd) {
        $Adb = $cmd.Source
    } elseif (Test-Path "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe") {
        $Adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
    } else {
        $Adb = "adb"
    }
}

$dev = (& $Adb devices 2>&1) -join "`n"
if ($dev -match "\tdevice") {
    Write-Host "撤销 adb reverse ..."
    & $Adb reverse --remove-all 2>&1 | Out-Null

    Write-Host "恢复手机设置 ..."
    & $Adb shell "settings put global stay_on_while_plugged_in 0" 2>&1 | Out-Null
    & $Adb shell "settings put system screen_off_timeout 60000" 2>&1 | Out-Null
    & $Adb shell "settings put secure lockscreen.disabled 0" 2>&1 | Out-Null
    & $Adb shell "settings put system accelerometer_rotation 1" 2>&1 | Out-Null
    & $Adb shell "settings put system user_rotation 0" 2>&1 | Out-Null
} else {
    Write-Host "手机未连接，跳过 adb 部分"
}

Write-Host "关闭本机服务 ..."
Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like "*$root\server.py*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Get-Process -Name "cyber-hud" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue

Write-Host "已停止。"
