# 一键打包 V2.0 绿色单文件版 cyber-hud.exe（状态监控 + DECK 触控宏键盘 + 内置二维码控制窗）
# 生成位置：.\dist\cyber-hud.exe

param(
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$workDir = Join-Path $env:TEMP "cyber-hud-build"

Write-Host "[1/2] 正在打包 V2.0 单文件 cyber-hud.exe ..." -ForegroundColor Cyan
& $Python -m PyInstaller `
    --noconfirm --clean --onefile --noconsole `
    --runtime-tmpdir "." `
    --icon "$root\cyber-hud.ico" `
    --name "cyber-hud" `
    --hidden-import "tray" `
    --hidden-import "deck" `
    --hidden-import "segno" `
    --add-data "$root\index.html;." `
    --add-data "$root\tokens.css;." `
    --add-data "$root\cyber-hud.ico;." `
    --exclude-module tkinter `
    --exclude-module unittest `
    --exclude-module pydoc `
    --exclude-module doctest `
    --exclude-module xmlrpc `
    --distpath "$root\dist" `
    --workpath "$workDir\work" `
    --specpath "$workDir" `
    "$root\server.py"

$exe = Join-Path $root "dist\cyber-hud.exe"
$sizeMB = [math]::Round((Get-Item $exe).Length / 1MB, 2)
Write-Host "[2/2] 打包完成：$exe ($sizeMB MB)" -ForegroundColor Green
