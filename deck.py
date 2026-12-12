"""V2.0 无线触控中控引擎（纯 ctypes Win32 + CoreAudio，零第三方依赖）。

功能：
  - 系统主音量读写与静音（CoreAudio IAudioEndpointVolume，eRender）
  - 麦克风一键闭麦与状态读取（CoreAudio IAudioEndpointVolume，eCapture）
  - 媒体控制键（播放/暂停、上一曲、下一曲）
  - 白名单宏按键执行：锁屏、息屏、快捷键（SendInput）、启动应用/目录/网址
  - 支持同目录 config.json 热加载自定义按键与可选 PIN 码保护
"""

import ctypes
import json
import os
import subprocess
import sys
import threading
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
ole32 = ctypes.WinDLL("ole32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.restype = wintypes.BOOL

user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.CloseClipboard.argtypes = []
user32.CloseClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.argtypes = []
user32.EmptyClipboard.restype = wintypes.BOOL
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
user32.IsClipboardFormatAvailable.restype = wintypes.BOOL

_CLIP_LOCK = threading.Lock()
MAX_CLIP_CHARS = 65536


def get_clipboard_text() -> str:
    """读取 Windows 系统剪贴板中的纯文本（纯 ctypes，非文本返回空字符串）。"""
    with _CLIP_LOCK:
        for _ in range(5):
            if user32.OpenClipboard(None):
                break
            time.sleep(0.02)
        else:
            return ""
        try:
            if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
                return ""
            hmem = user32.GetClipboardData(CF_UNICODETEXT)
            if not hmem:
                return ""
            ptr = kernel32.GlobalLock(hmem)
            if not ptr:
                return ""
            try:
                text = ctypes.wstring_at(ptr)
                return text[:MAX_CLIP_CHARS]
            finally:
                kernel32.GlobalUnlock(hmem)
        except Exception:
            return ""
        finally:
            user32.CloseClipboard()


def set_clipboard_text(text: str) -> bool:
    """写入纯文本到 Windows 系统剪贴板（纯 ctypes）。"""
    s = str(text or "")[:MAX_CLIP_CHARS]
    data = (s + "\0").encode("utf-16-le")
    with _CLIP_LOCK:
        for _ in range(5):
            if user32.OpenClipboard(None):
                break
            time.sleep(0.02)
        else:
            return False
        try:
            user32.EmptyClipboard()
            hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
            if not hmem:
                return False
            ptr = kernel32.GlobalLock(hmem)
            if not ptr:
                return False
            try:
                ctypes.memmove(ptr, data, len(data))
            finally:
                kernel32.GlobalUnlock(hmem)
            return bool(user32.SetClipboardData(CF_UNICODETEXT, hmem))
        except Exception:
            return False
        finally:
            user32.CloseClipboard()

# ---------- CoreAudio COM GUID & vtable helpers ----------

class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _make_guid(s: str) -> GUID:
    s = s.strip("{}")
    p = s.split("-")
    b4 = bytes.fromhex(p[3] + p[4])
    return GUID(int(p[0], 16), int(p[1], 16), int(p[2], 16), (ctypes.c_ubyte * 8)(*b4))


CLSID_MMDEVICE_ENUM = _make_guid("BCDE0395-E52F-467C-8E3D-C4579291692E")
IID_MMDEVICE_ENUM = _make_guid("A95664D2-9614-4F35-A746-DE8DB63617E6")
IID_AUDIO_ENDPOINT_VOL = _make_guid("5CDF2C82-841E-4546-9722-0CF74078229A")

CLSCTX_ALL = 23
E_RENDER = 0   # 扬声器 / 耳机
E_CAPTURE = 1  # 麦克风
E_CONSOLE = 0
E_COMM = 2

ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
ole32.CoInitializeEx.restype = ctypes.c_long
ole32.CoUninitialize.argtypes = []
ole32.CoCreateInstance.argtypes = [
    ctypes.POINTER(GUID), ctypes.c_void_p, wintypes.DWORD,
    ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p),
]
ole32.CoCreateInstance.restype = ctypes.c_long

_COM_LOCK = threading.Lock()


def _vtable_fn(ptr, index, restype, *argtypes):
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    proto = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
    return proto(vtbl[index])


def _com_release(ptr):
    if ptr:
        try:
            _vtable_fn(ptr, 2, wintypes.ULONG)(ptr)
        except Exception:
            pass


def _with_endpoint_volume(data_flow: int, fn, role: int = E_CONSOLE):
    """在 COM 上下文中获取默认音频设备的 IAudioEndpointVolume 并执行回调。"""
    with _COM_LOCK:
        hr_init = ole32.CoInitializeEx(None, 0x0)  # COINIT_MULTITHREADED
        need_uninit = hr_init in (0, 1)
        enum_ptr = ctypes.c_void_p()
        dev_ptr = ctypes.c_void_p()
        vol_ptr = ctypes.c_void_p()
        try:
            hr = ole32.CoCreateInstance(
                ctypes.byref(CLSID_MMDEVICE_ENUM),
                None,
                CLSCTX_ALL,
                ctypes.byref(IID_MMDEVICE_ENUM),
                ctypes.byref(enum_ptr),
            )
            if hr != 0 or not enum_ptr.value:
                return None

            get_def = _vtable_fn(
                enum_ptr.value, 4, ctypes.c_long,
                wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p),
            )
            hr = get_def(enum_ptr.value, data_flow, role, ctypes.byref(dev_ptr))
            if hr != 0 or not dev_ptr.value:
                return None

            activate = _vtable_fn(
                dev_ptr.value, 3, ctypes.c_long,
                ctypes.POINTER(GUID), wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
            )
            hr = activate(dev_ptr.value, ctypes.byref(IID_AUDIO_ENDPOINT_VOL), CLSCTX_ALL, None, ctypes.byref(vol_ptr))
            if hr != 0 or not vol_ptr.value:
                return None

            return fn(vol_ptr.value)
        except Exception:
            return None
        finally:
            _com_release(vol_ptr.value)
            _com_release(dev_ptr.value)
            _com_release(enum_ptr.value)
            if need_uninit:
                ole32.CoUninitialize()


def get_audio_state() -> dict:
    def _read(vptr):
        lvl = ctypes.c_float(0.0)
        muted = ctypes.c_int(0)
        _vtable_fn(vptr, 9, ctypes.c_long, ctypes.POINTER(ctypes.c_float))(vptr, ctypes.byref(lvl))
        _vtable_fn(vptr, 15, ctypes.c_long, ctypes.POINTER(ctypes.c_int))(vptr, ctypes.byref(muted))
        return int(round(max(0.0, min(1.0, lvl.value)) * 100)), bool(muted.value)

    spk = _with_endpoint_volume(E_RENDER, _read, E_CONSOLE)
    mic = _with_endpoint_volume(E_CAPTURE, _read, E_COMM) or _with_endpoint_volume(E_CAPTURE, _read, E_CONSOLE)
    return {
        "volume": spk[0] if spk else 0,
        "muted": spk[1] if spk else False,
        "hasSpeaker": spk is not None,
        "micMuted": mic[1] if mic else False,
        "hasMic": mic is not None,
    }


def set_speaker_volume(pct: int) -> dict:
    val = max(0, min(100, int(pct))) / 100.0

    def _set(vptr):
        _vtable_fn(vptr, 7, ctypes.c_long, ctypes.c_float, ctypes.c_void_p)(vptr, ctypes.c_float(val), None)
        if val > 0:
            _vtable_fn(vptr, 14, ctypes.c_long, ctypes.c_int, ctypes.c_void_p)(vptr, 0, None)
        return True

    _with_endpoint_volume(E_RENDER, _set, E_CONSOLE)
    return get_audio_state()


def toggle_speaker_mute() -> dict:
    def _toggle(vptr):
        muted = ctypes.c_int(0)
        _vtable_fn(vptr, 15, ctypes.c_long, ctypes.POINTER(ctypes.c_int))(vptr, ctypes.byref(muted))
        _vtable_fn(vptr, 14, ctypes.c_long, ctypes.c_int, ctypes.c_void_p)(vptr, 0 if muted.value else 1, None)
        return True

    _with_endpoint_volume(E_RENDER, _toggle, E_CONSOLE)
    return get_audio_state()


def toggle_mic_mute() -> dict:
    def _toggle(vptr):
        muted = ctypes.c_int(0)
        _vtable_fn(vptr, 15, ctypes.c_long, ctypes.POINTER(ctypes.c_int))(vptr, ctypes.byref(muted))
        _vtable_fn(vptr, 14, ctypes.c_long, ctypes.c_int, ctypes.c_void_p)(vptr, 0 if muted.value else 1, None)
        return True

    res = _with_endpoint_volume(E_CAPTURE, _toggle, E_COMM)
    if not res:
        _with_endpoint_volume(E_CAPTURE, _toggle, E_CONSOLE)
    return get_audio_state()


# ---------- Win32 SendInput 键盘/媒体键模拟 ----------

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002

EXTENDED_VKS = {0x5B, 0x5C, 0xA2, 0xA3, 0xA4, 0xA5, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2C, 0x2D, 0x2E, 0xAD, 0xAE, 0xAF, 0xB0, 0xB1, 0xB2, 0xB3}

VK_MAP = {
    "ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12,
    "win": 0x5B, "lwin": 0x5B, "rwin": 0x5C,
    "esc": 0x1B, "escape": 0x1B, "tab": 0x09, "enter": 0x0D, "space": 0x20,
    "backspace": 0x08, "delete": 0x2E, "del": 0x2E, "prtsc": 0x2C, "printscreen": 0x2C,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "home": 0x24, "end": 0x23, "pgup": 0x21, "pgdn": 0x22,
    "volume_mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF,
    "media_next": 0xB0, "media_prev": 0xB1, "media_stop": 0xB2, "media_play_pause": 0xB3,
}
for _i in range(1, 13):
    VK_MAP[f"f{_i}"] = 0x6F + _i
for _c in "abcdefghijklmnopqrstuvwxyz":
    VK_MAP[_c] = ord(_c.upper())
for _d in "0123456789":
    VK_MAP[_d] = ord(_d)


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("_pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUT_UNION)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
user32.MapVirtualKeyW.restype = wintypes.UINT
user32.LockWorkStation.argtypes = []
user32.LockWorkStation.restype = wintypes.BOOL
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
user32.PostMessageW.restype = wintypes.BOOL


def _key_input(vk: int, up: bool = False) -> INPUT:
    scan = user32.MapVirtualKeyW(vk, 0) & 0xFF
    flags = (KEYEVENTF_EXTENDEDKEY if vk in EXTENDED_VKS else 0) | (KEYEVENTF_KEYUP if up else 0)
    return INPUT(type=INPUT_KEYBOARD, u=_INPUT_UNION(ki=KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)))


def send_hotkey(combo: str) -> bool:
    parts = [p.strip().lower() for p in (combo or "").split("+") if p.strip()]
    vks = [VK_MAP[p] for p in parts if p in VK_MAP]
    if not vks:
        return False
    for vk in vks:
        inp = _key_input(vk, False)
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        time.sleep(0.015)
    time.sleep(0.03)
    for vk in reversed(vks):
        inp = _key_input(vk, True)
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        time.sleep(0.015)
    return True


def _clean_env():
    env = os.environ.copy()
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        mp = os.path.normcase(os.path.abspath(meipass))
        parts = [p for p in env.get("PATH", "").split(os.pathsep) if p and os.path.normcase(os.path.abspath(p)) != mp]
        env["PATH"] = os.pathsep.join(parts)
        env.pop("_MEIPASS2", None)
    return env


def _shell_open(target: str, params: str = "") -> bool:
    # 清除进程 PATH 中的 _MEIPASS，防止 ShellExecuteW 拉起的 Taskmgr.exe 等系统程序加载到 PyInstaller 临时目录的旧/异版 DLL 报 0xc0000142
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        mp = os.path.normcase(os.path.abspath(meipass))
        parts = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p and os.path.normcase(os.path.abspath(p)) != mp]
        os.environ["PATH"] = os.pathsep.join(parts)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    shell32.ShellExecuteW.argtypes = [
        wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR,
        wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_int,
    ]
    shell32.ShellExecuteW.restype = wintypes.HINSTANCE
    cwd = os.path.expanduser("~")
    res = shell32.ShellExecuteW(None, "open", target, params or None, cwd, 1)
    return bool(res and int(res) > 32)


def trigger_screenshot() -> bool:
    """调用 Windows 原生区域截屏协议 ms-screenclip:（不受管理员前台窗口 UIPI 拦截）。"""
    if _shell_open("ms-screenclip:"):
        return True
    return send_hotkey("win+shift+s")


CLSID_SHELL_APP = _make_guid("13709620-C279-11CE-A49E-444553540000")
IID_IDISPATCH = _make_guid("00020400-0000-0000-C000-000000000046")
IID_NULL = GUID(0, 0, 0, (ctypes.c_ubyte * 8)())


class _DISPPARAMS(ctypes.Structure):
    _fields_ = [
        ("rgvarg", ctypes.c_void_p),
        ("rgdispidNamedArgs", ctypes.c_void_p),
        ("cArgs", wintypes.UINT),
        ("cNamedArgs", wintypes.UINT),
    ]


def _com_toggle_desktop() -> bool:
    """在独立 STA 线程中调用 Shell.Application.ToggleDesktop()（兼容 Win10/Win11 且不受 UIPI 拦截）。"""
    result = [False]

    def _worker():
        hr_init = ole32.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED
        need_uninit = hr_init in (0, 1)
        disp_ptr = ctypes.c_void_p()
        try:
            hr = ole32.CoCreateInstance(
                ctypes.byref(CLSID_SHELL_APP),
                None,
                CLSCTX_ALL,
                ctypes.byref(IID_IDISPATCH),
                ctypes.byref(disp_ptr),
            )
            if hr != 0 or not disp_ptr.value:
                return
            get_ids = _vtable_fn(
                disp_ptr.value, 5, ctypes.c_long,
                ctypes.POINTER(GUID), ctypes.POINTER(wintypes.LPCWSTR),
                wintypes.UINT, wintypes.LCID, ctypes.POINTER(ctypes.c_long),
            )
            name = wintypes.LPCWSTR("ToggleDesktop")
            dispid = ctypes.c_long()
            hr = get_ids(disp_ptr.value, ctypes.byref(IID_NULL), ctypes.byref(name), 1, 0x0400, ctypes.byref(dispid))
            if hr != 0:
                return
            invoke = _vtable_fn(
                disp_ptr.value, 6, ctypes.c_long,
                ctypes.c_long, ctypes.POINTER(GUID), wintypes.LCID, wintypes.WORD,
                ctypes.POINTER(_DISPPARAMS), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
            )
            params = _DISPPARAMS(None, None, 0, 0)
            hr = invoke(disp_ptr.value, dispid.value, ctypes.byref(IID_NULL), 0x0400, 1, ctypes.byref(params), None, None, None)
            result[0] = (hr == 0)
        except Exception:
            pass
        finally:
            _com_release(disp_ptr.value)
            if need_uninit:
                ole32.CoUninitialize()

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    t.join(timeout=2.0)
    return result[0]


def trigger_toggle_desktop() -> bool:
    """通过 Windows Shell COM 接口切换显示桌面（不受管理员前台窗口 UIPI 拦截，兼容 Win11）。"""
    if _com_toggle_desktop():
        return True
    return send_hotkey("win+d")


def trigger_media(cmd: str) -> dict:
    mapping = {
        "play_pause": "media_play_pause",
        "prev": "media_prev",
        "next": "media_next",
        "vol_up": "volume_up",
        "vol_down": "volume_down",
    }
    if cmd == "mute":
        return toggle_speaker_mute()
    if cmd == "mic_mute":
        return toggle_mic_mute()
    key = mapping.get(cmd)
    if key:
        send_hotkey(key)
        time.sleep(0.05)
    return get_audio_state()


def _monitor_off():
    # 延迟 0.25s 发送息屏消息，防止点击瞬间被输入事件立刻唤醒
    def _do():
        time.sleep(0.25)
        user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)  # HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, POWER_OFF

    threading.Thread(target=_do, daemon=True).start()


def _launch_app(target: str, args=None):
    if not target:
        return False
    # 优先走 ShellExecuteW（正确处理 Taskmgr 等 UAC 程序，且避免继承 PyInstaller _MEI 临时目录 DLL 导致 0xc0000142）
    if not args:
        if _shell_open(target):
            return True
    else:
        params = subprocess.list2cmdline(list(args)) if isinstance(args, list) else str(args)
        if _shell_open(target, params):
            return True
    cmd = [target] + (list(args) if isinstance(args, list) else [])
    try:
        subprocess.Popen(
            cmd,
            env=_clean_env(),
            cwd=os.path.expanduser("~"),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if target.lower().endswith(".bat") else 0,
            close_fds=True,
        )
        return True
    except OSError:
        return False


# ---------- 默认配置（办公开发全能 8 键）+ config.json 热加载 ----------

DEFAULT_CONFIG = {
    "pin": "",
    "buttons": [
        {"id": "lock",  "label": "锁屏",     "sub": "LOCK PC",   "icon": "⛨", "color": "magenta", "type": "lock"},
        {"id": "shot",  "label": "区域截图", "sub": "SNIP TOOL", "icon": "✂", "color": "cyan",    "type": "screenshot"},
        {"id": "mic",   "label": "一键闭麦", "sub": "MIC MUTE",  "icon": "🎙", "color": "yellow",  "type": "mic_mute"},
        {"id": "task",  "label": "任务管理", "sub": "TASKMGR",   "icon": "▤", "color": "cyan",    "type": "launch", "value": "taskmgr.exe"},
        {"id": "term",  "label": "终端",     "sub": "TERMINAL",  "icon": ">_", "color": "lime",   "type": "terminal"},
        {"id": "desk",  "label": "显示桌面", "sub": "DESKTOP",   "icon": "▣", "color": "cyan",    "type": "desktop"},
        {"id": "calc",  "label": "计算器",   "sub": "CALC",      "icon": "⊞", "color": "yellow",  "type": "launch", "value": "calc.exe"},
        {"id": "sleep", "label": "一键息屏", "sub": "DISP OFF",  "icon": "☾", "color": "magenta", "type": "monitor_off"},
    ],
}


def _config_path() -> str:
    if getattr(sys, "frozen", False):
        base = os.path.dirname(os.path.abspath(sys.executable))
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "config.json")


def ensure_config_file() -> str:
    """确保程序同目录存在 config.json（若不存在则写入默认配置），返回文件路径。"""
    path = _config_path()
    if not os.path.isfile(path):
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)
        except OSError:
            pass
    return path


def _normalize_pages(raw: dict) -> list:
    """将 config.json 中的 pages 或平铺 buttons 统一规范化为 [{"name": str, "buttons": [...]}]。"""
    raw_pages = raw.get("pages")
    if isinstance(raw_pages, list) and raw_pages:
        pages = []
        for idx, p in enumerate(raw_pages[:8]):
            if not isinstance(p, dict):
                continue
            btns = [b for b in (p.get("buttons") or []) if isinstance(b, dict)][:8]
            if not btns:
                continue
            name = str(p.get("name") or f"P{idx + 1}").strip() or f"P{idx + 1}"
            pages.append({"name": name, "buttons": btns})
        if pages:
            return pages

    raw_btns = raw.get("buttons")
    btns = [b for b in raw_btns if isinstance(b, dict)][:32] if isinstance(raw_btns, list) else list(DEFAULT_CONFIG["buttons"])
    if not btns:
        btns = list(DEFAULT_CONFIG["buttons"])
    if len(btns) <= 8:
        return [{"name": "DECK", "buttons": btns}]
    pages = []
    for i in range(0, len(btns), 8):
        pages.append({"name": f"P{i // 8 + 1}", "buttons": btns[i:i + 8]})
    return pages


class DeckManager:
    def __init__(self):
        self._lock = threading.Lock()
        self._mtime = None
        self._cfg = {
            "pin": "",
            "pages": _normalize_pages(DEFAULT_CONFIG),
        }

    def _all_buttons(self) -> list:
        out = []
        for p in self._cfg.get("pages", []):
            out.extend(p.get("buttons", []))
        return out

    def _reload_if_needed(self):
        path = _config_path()
        try:
            if not os.path.isfile(path):
                self._cfg = {"pin": "", "pages": _normalize_pages(DEFAULT_CONFIG)}
                self._mtime = None
                return
            mt = os.path.getmtime(path)
            if mt != self._mtime:
                with open(path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                self._cfg = {
                    "pin": str(raw.get("pin") or "").strip(),
                    "pages": _normalize_pages(raw),
                }
                self._mtime = mt
        except Exception:
            pass

    def pin_required(self) -> bool:
        with self._lock:
            self._reload_if_needed()
            return bool(self._cfg.get("pin"))

    def check_pin(self, supplied: str) -> bool:
        with self._lock:
            self._reload_if_needed()
            expected = self._cfg.get("pin") or ""
            return (not expected) or (str(supplied or "").strip() == expected)

    def state(self) -> dict:
        with self._lock:
            self._reload_if_needed()
            pages = []
            for p in self._cfg.get("pages", []):
                pages.append({
                    "name": p.get("name", "DECK"),
                    "buttons": [
                        {
                            "id": b.get("id", ""),
                            "label": b.get("label", ""),
                            "sub": b.get("sub", ""),
                            "icon": b.get("icon", "◆"),
                            "color": b.get("color", "cyan"),
                            "type": b.get("type", ""),
                        }
                        for b in p.get("buttons", [])
                    ],
                })
            pin_req = bool(self._cfg.get("pin"))
        audio = get_audio_state()
        return {
            "ok": True,
            "pinRequired": pin_req,
            "audio": audio,
            "buttons": pages[0]["buttons"] if pages else [],
            "pages": pages,
        }

    def execute(self, payload: dict) -> dict:
        if not isinstance(payload, dict):
            return {"ok": False, "msg": "invalid payload"}

        if "volume" in payload:
            audio = set_speaker_volume(payload["volume"])
            return {"ok": True, "msg": f"音量 {audio['volume']}%", "audio": audio}

        if "media" in payload:
            audio = trigger_media(str(payload["media"]))
            return {"ok": True, "msg": "OK", "audio": audio}

        action_id = str(payload.get("id") or "").strip()
        if not action_id:
            return {"ok": False, "msg": "missing action id"}

        with self._lock:
            self._reload_if_needed()
            btn = next((b for b in self._all_buttons() if b.get("id") == action_id), None)

        if not btn:
            return {"ok": False, "msg": f"unknown action: {action_id}"}

        kind = str(btn.get("type") or "").lower()
        val = btn.get("value")
        msg = btn.get("label") or action_id

        if kind == "lock":
            user32.LockWorkStation()
            return {"ok": True, "msg": "已锁屏", "audio": get_audio_state()}
        if kind == "screenshot":
            ok = trigger_screenshot()
            return {"ok": ok, "msg": "已启动区域截图" if ok else "截图启动失败", "audio": get_audio_state()}
        if kind == "desktop":
            ok = trigger_toggle_desktop()
            return {"ok": ok, "msg": "已切换桌面" if ok else "切换桌面失败", "audio": get_audio_state()}
        if kind == "monitor_off":
            _monitor_off()
            return {"ok": True, "msg": "即将息屏", "audio": get_audio_state()}
        if kind == "mic_mute":
            audio = toggle_mic_mute()
            return {"ok": True, "msg": "麦克风已静音" if audio["micMuted"] else "麦克风已开启", "audio": audio}
        if kind == "speaker_mute":
            audio = toggle_speaker_mute()
            return {"ok": True, "msg": "已静音" if audio["muted"] else "已恢复声音", "audio": audio}
        if kind == "hotkey":
            if str(val or "").strip().lower() == "win+shift+s":
                ok = trigger_screenshot()
            elif str(val or "").strip().lower() == "win+d":
                ok = trigger_toggle_desktop()
            else:
                ok = send_hotkey(str(val or ""))
            return {"ok": ok, "msg": f"已触发 {msg}" if ok else "快捷键无效", "audio": get_audio_state()}
        if kind == "terminal":
            ok = _launch_app("wt.exe") or _launch_app("powershell.exe")
            return {"ok": ok, "msg": "已打开终端" if ok else "打开终端失败", "audio": get_audio_state()}
        if kind == "launch":
            ok = _launch_app(str(val or ""), btn.get("args"))
            return {"ok": ok, "msg": f"已启动 {msg}" if ok else f"启动失败: {val}", "audio": get_audio_state()}

        return {"ok": False, "msg": f"unsupported type: {kind}"}
