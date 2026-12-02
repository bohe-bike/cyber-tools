# Changelog

## v2.0.2 (2026-12-02)
- 修复 PyInstaller 单文件启动 `taskmgr.exe` / `explorer.exe` 等系统应用时因继承 `_MEIPASS` 临时目录 `PATH` 导致的 `0xc0000142` 报错，统一改用清理后的 `PATH` + `ShellExecuteW` 启动。

## v2.0.1 (2026-12-02)
- 区域截图改为直接唤起 Windows 原生 `ms-screenclip:` 协议，显示桌面改用 Windows Shell 桌面切换接口，不受管理员前台窗口 UIPI 限制。
- `/api/metrics` 新增版本字段 `ver`，电脑端升级版本后手机端自动刷新绕过旧缓存。

## v2.0.0 (2026-12-02)
- 新增 **`DECK` 无线触控宏键盘**，顶栏增加 `[HUD | DECK]` 切页按钮并支持左右滑动手势。
- 新增纯 `ctypes` Windows CoreAudio 音频引擎（[deck.py](deck.py)）：实时读写电脑主音量、扬声器静音与麦克风闭麦状态。
- 内置 4×2 办公开发全能 8 键宏面板（锁屏、区域截图、一键闭麦、任务管理、终端、显示桌面、计算器、一键息屏）。
- 支持同目录 `config.json` 热加载自定义按钮与可选 4 位 PIN 配对保护。

## v1.5.0 (2026-12-01)
- 新增原生 Windows 桌面控制窗口（内置 Win32 GDI 高清二维码绘制，一键切换热点/Wi-Fi 码）+ 系统托盘驻留 + 开机自动启动 + 单实例防双开。
- 新增 `/connect` 高清 SVG 扫码直连页与终端二维码。
- 新增 4 套赛博配色一键换肤（`Night City` / `Arasaka` / `Matrix` / `Stealth`）与夜间自动降光（23:00–07:00）。
- 新增高负载/高温/满盘闪烁告警与每分钟 1px 防烧屏微位移。

## v1.0.0 (2026-12-01)
- 重构为面向手机横屏的非对称三栏赛博朋克驾驶舱 HUD（45° 双层真切角、SVG 弧形仪表、60s 负载波形、每核 LED 频谱、双通道网络示波器、Top 进程、OLED `MINI` 待机模式）。
- 零第三方依赖 Windows `ctypes` 硬件指标采集与单文件 `cyber-hud.exe` 打包支持。
