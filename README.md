# CYBER//HUD (`cyber-tools`)

把闲置手机变成一块**赛博朋克风格的电脑状态副屏 + 无线触控宏键盘（平替 Stream Deck）**。

手机端**零安装、免 Root**，只需打开系统浏览器；电脑端采用纯 Python 标准库 + Windows 原生 `ctypes` API（零重型框架依赖），可一键打包为约 **10 MB 的绿色单文件 `cyber-hud.exe`**，拷到任意 Windows 电脑双击即用。

---

## 核心特性

### 1. `HUD` 赛博朋克三栏硬件驾驶舱
- **专为手机横屏精调**（`680×330` ~ `1024×600`，同时兼容竖屏）：45° 双层真切角卡片、全等宽数字防抖动布局。
- **01 // CPU**：270° SVG 弧形仪表、型号铭牌、`PEAK / AVG / CLK`、60s 实时负载示波曲线、每核 LED 分段频谱柱。
- **02 // GPU**（NVIDIA `nvidia-smi`）：利用率弧形仪表、温度、功耗（W）、风扇转速、显存容量与分段进度条。
- **03 // RAM · DISK**：内存占比大字 + 分段条、最多 4 块磁盘剩余空间与占用率。
- **04 // NETLINK**：双通道独立示波曲线（`▼ RX` / `▲ TX`）与自动量程标尺。
- **05 // PROCS**：CPU 占用 Top 4 进程实时列表（含内存占用与热度条）。
- **视觉与护屏**：
  - 点击左上角徽章一键切换 **4 套赛博配色**：`Night City 青黄` / `Arasaka 红黑` / `Matrix 翠绿` / `Stealth 夜间暗光`。
  - 夜间自动降光（`23:00–07:00`）、异常阈值红光闪烁告警、每分钟 1px 防烧屏微位移。
  - 双击屏幕或点 `MINI` 进入极简待机大字模式；点 `⛶` 一键全屏横屏。

### 2. `DECK` 无线触控宏键盘（Stream Deck 平替）
- 顶栏 `[ HUD | DECK ]` 点击切换，或手机横屏**左右滑动**无缝切换。
- **媒体与系统音量条**：`⏮` / `⏯` / `⏭` / `🔊 静音` + Windows 主音量触控滑块（纯 `ctypes` CoreAudio 实时同步）。
- **4×2 赛博触控按键**：默认内置办公开发全能 8 键（锁屏、区域截图 `ms-screenclip:`、一键闭麦且实时红灯同步麦克风状态、任务管理器、终端、显示桌面、计算器、一键息屏）。
- **热加载自定义**：修改同目录 [config.json](config.json) 保存即生效，无需重启；可选配置 4 位 PIN 保护。

### 3. 极简桌面控制窗 & 扫码直连
- 双击 `cyber-hud.exe` 弹出原生 Windows 控制窗，**窗口内直接绘制高清二维码**（支持在「移动热点」与「局域网 Wi-Fi」之间一键切换），不依赖外部浏览器。
- 支持最小化到系统托盘、单实例防双开、一键开关「开机自动启动（静默进托盘）」、端口占用自动顺延。

---

## 快速开始

### 方式一：直接运行绿色单文件 EXE（推荐，免装 Python）
1. 将 `dist/cyber-hud.exe` 复制到任意有写权限的目录，双击运行。
2. 首次启动若弹出 Windows 防火墙提示，勾选「专用网络 + 公用网络」并允许。
3. 手机连接**电脑移动热点**（最稳，绕开公司 Wi-Fi 隔离）或**同一路由器 Wi-Fi**，直接扫描窗口左侧二维码即可打开副屏。

### 方式二：从源码运行（Python 3.9+）
```powershell
# 可选：安装 segno 以启用终端/窗口/网页二维码（不装也能跑）
pip install -r requirements.txt

# 启动服务（默认 0.0.0.0:8848，命令行模式自动打印终端二维码）
python server.py

# 指定端口或启用桌面控制窗+托盘模式
python server.py 8850 --tray
```

### 方式三：USB 数据线模式（免 Wi-Fi、边充边亮）
手机开启「USB 调试」连上电脑后运行：
```powershell
# 横屏锁死 + 常亮 + adb reverse 隧道
powershell -ExecutionPolicy Bypass -File .\start-dashboard.ps1 -Landscape

# 停止并恢复手机原息屏/锁屏设置
powershell -ExecutionPolicy Bypass -File .\stop-dashboard.ps1
```

---

## 自定义按键与安全配置（`config.json`）

将 [config.json](config.json) 放在 `cyber-hud.exe`（或 `server.py`）同目录下即可热加载自定义按键：

```json
{
  "pin": "",
  "buttons": [
    { "id": "lock",  "label": "锁屏",     "sub": "LOCK PC",   "icon": "⛨", "color": "magenta", "type": "lock" },
    { "id": "shot",  "label": "区域截图", "sub": "SNIP TOOL", "icon": "✂", "color": "cyan",    "type": "screenshot" },
    { "id": "mic",   "label": "一键闭麦", "sub": "MIC MUTE",  "icon": "🎙", "color": "yellow",  "type": "mic_mute" },
    { "id": "term",  "label": "终端",     "sub": "TERMINAL",  "icon": ">_", "color": "lime",   "type": "terminal" },
    { "id": "code",  "label": "VS Code",  "sub": "EDITOR",    "icon": "◈", "color": "cyan",    "type": "launch", "value": "code" }
  ]
}
```

| 字段 / `type` | 说明 |
|---|---|
| `pin` | 留空 `""` 免验证；填入如 `"1234"` 后手机端首次控制需输入 PIN |
| `color` | 霓虹按键配色：`cyan` / `yellow` / `magenta` / `lime` |
| `lock` / `monitor_off` | 锁屏 / 一键息屏 |
| `screenshot` / `desktop` | Windows 原生区域截图（`ms-screenclip:`）/ 切换显示桌面 |
| `mic_mute` / `speaker_mute` | 切换麦克风静音（实时联动按键红灯）/ 切换扬声器静音 |
| `terminal` | 打开 Windows Terminal（无则回退 PowerShell） |
| `hotkey` | 触发组合键，`value` 如 `"ctrl+shift+b"`、`"alt+tab"` |
| `launch` | 打开任意应用、目录或网址，`value` 如 `"notepad.exe"` / `"D:\\Work"`，可选 `args` 数组 |

> **安全机制**：后端仅接受 `config.json` 白名单中预注册的 `id`，不接受前端直接传入任意命令或路径。

---

## 自行打包单文件 EXE

```powershell
pip install -r requirements-dev.txt
powershell -ExecutionPolicy Bypass -File .\build-exe.ps1
```
打包完成后输出在 `dist\cyber-hud.exe`。

---

## 常见问题排查

1. **同一 Wi-Fi 下手机打开一直转圈**：
   - 检查 Windows 防火墙是否放行端口（管理员 PowerShell 执行）：
     ```powershell
     New-NetFirewallRule -DisplayName "CYBER-HUD 8848" -Direction Inbound -Protocol TCP -LocalPort 8848 -Action Allow -Profile Any
     ```
   - 若公司/公共 Wi-Fi 开启了 **AP 客户端隔离**，建议打开电脑自带的 **Windows 移动热点**，手机连电脑热点后扫 `192.168.137.1:8848`。
2. **纯 Wi-Fi 模式下保持手机常亮**：在安卓/鸿蒙「开发者选项」开启 **「充电时保持唤醒状态」** 即可免 ADB 永久亮屏。
3. **非 NVIDIA 显卡**：当前 GPU 模块通过 `nvidia-smi` 采集，非 N 卡环境会优雅显示 `GPU N/A`，不影响其他全部功能。

---

## 项目结构与路线图

| 文件 | 说明 |
|---|---|
| [server.py](server.py) | 内置 HTTP 服务、`/api/metrics`、`/api/deck`、`/connect` 扫码页与入口 |
| [metrics.py](metrics.py) | 纯 `ctypes` Windows 硬件指标采集线程 |
| [deck.py](deck.py) | 纯 `ctypes` CoreAudio 音量/麦克风控制、宏按键执行与 `config.json` 热加载 |
| [tray.py](tray.py) | 纯 `ctypes` 原生 Windows 二维码控制窗、系统托盘与开机自启 |
| [index.html](index.html) / [tokens.css](tokens.css) | 赛博朋克前端单页（`HUD` / `DECK` / `MINI` 与 4 套主题变量） |
| [build-exe.ps1](build-exe.ps1) | PyInstaller 单文件打包脚本 |
| [ROADMAP.md](ROADMAP.md) | 后续 V3.0（番茄钟/聚焦清单）与 V4.0（通知推送/剪贴板快传）规划 |
