"""Windows 原生桌面控制窗口（内置高清二维码绘制）+ 系统托盘驻留 + 单实例唤醒 + 开机自启。"""

import ctypes
import os
import sys
import winreg
from ctypes import wintypes

try:
    import segno
except ImportError:
    segno = None

user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
ole32 = ctypes.WinDLL("ole32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WPARAM = ctypes.c_size_t
LPARAM = ctypes.c_ssize_t

WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM)

APP_CLASS_NAME = "CyberHudMainWindow_v15"

WM_DESTROY = 0x0002
WM_PAINT = 0x000F
WM_CLOSE = 0x0010
WM_SETFONT = 0x0030
WM_COMMAND = 0x0111
WM_USER = 0x0400
WM_TRAY = WM_USER + 20
WM_SHOW_PANEL = WM_USER + 21

WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
NIN_BALLOONUSERCLICK = 0x0405

WS_OVERLAPPED = 0x00000000
WS_CAPTION = 0x00C00000
WS_SYSMENU = 0x00080000
WS_MINIMIZEBOX = 0x00020000
WS_VISIBLE = 0x10000000
WS_CHILD = 0x40000000
WS_TABSTOP = 0x00010000
WS_BORDER = 0x00800000
WS_EX_CLIENTEDGE = 0x00000200

BS_PUSHBUTTON = 0x00000000
BS_DEFPUSHBUTTON = 0x00000001
BS_AUTOCHECKBOX = 0x00000003
BM_SETCHECK = 0x00F1
BST_UNCHECKED = 0
BST_CHECKED = 1

ES_MULTILINE = 0x0004
ES_READONLY = 0x0800
ES_AUTOHSCROLL = 0x0080

SW_HIDE = 0
SW_MINIMIZE = 6
SW_RESTORE = 9

SM_CXSCREEN = 0
SM_CYSCREEN = 1
COLOR_BTNFACE = 15

NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002

NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004
NIF_INFO = 0x00000010
NIIF_INFO = 0x00000001

IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
LR_DEFAULTSIZE = 0x0040
IDI_APPLICATION = 32512
IDC_ARROW = 32512

MF_STRING = 0x0000
MF_GRAYED = 0x0001
MF_CHECKED = 0x0008
MF_SEPARATOR = 0x0800
TPM_LEFTALIGN = 0x0000
TPM_BOTTOMALIGN = 0x0020
TPM_RIGHTBUTTON = 0x0002

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

ID_SHOW = 1000
ID_NEXT_QR = 1001
ID_COPY_URL = 1002
ID_COPY_LOCAL = 1003
ID_AUTOSTART = 1004
ID_MIN_TRAY = 1005
ID_QUIT = 1006
ID_REFRESH_NET = 1007
ID_FIREWALL = 1008
ID_EDIT_CONFIG = 1009

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "CyberHUD"


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uTimeoutOrVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", GUID),
        ("hBalloonIcon", wintypes.HICON),
    ]


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [
        ("hdc", wintypes.HDC),
        ("fErase", wintypes.BOOL),
        ("rcPaint", RECT),
        ("fRestore", wintypes.BOOL),
        ("fIncUpdate", wintypes.BOOL),
        ("rgbReserved", ctypes.c_byte * 32),
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", WPARAM),
        ("lParam", LPARAM),
        ("time", wintypes.DWORD),
        ("pt", POINT),
    ]


# 显式声明 64 位 Win32 API 签名
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.restype = wintypes.BOOL

gdi32.CreateFontW.argtypes = [
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
    wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
    wintypes.LPCWSTR,
]
gdi32.CreateFontW.restype = wintypes.HFONT
gdi32.CreateSolidBrush.argtypes = [wintypes.COLORREF]
gdi32.CreateSolidBrush.restype = wintypes.HBRUSH
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL

user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.RegisterClassW.restype = wintypes.ATOM
user32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
user32.RegisterWindowMessageW.restype = wintypes.UINT
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]
user32.CreateWindowExW.restype = wintypes.HWND
user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.LoadImageW.restype = wintypes.HANDLE
user32.LoadIconW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR]
user32.LoadIconW.restype = wintypes.HICON
user32.LoadCursorW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR]
user32.LoadCursorW.restype = wintypes.HANDLE
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.UpdateWindow.argtypes = [wintypes.HWND]
user32.UpdateWindow.restype = wintypes.BOOL
user32.InvalidateRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT), wintypes.BOOL]
user32.InvalidateRect.restype = wintypes.BOOL
user32.BeginPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.BeginPaint.restype = wintypes.HDC
user32.EndPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.EndPaint.restype = wintypes.BOOL
user32.FillRect.argtypes = [wintypes.HDC, ctypes.POINTER(RECT), wintypes.HBRUSH]
user32.FillRect.restype = ctypes.c_int
user32.FrameRect.argtypes = [wintypes.HDC, ctypes.POINTER(RECT), wintypes.HBRUSH]
user32.FrameRect.restype = ctypes.c_int
user32.SetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
user32.SetWindowTextW.restype = wintypes.BOOL
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.SendMessageW.restype = LRESULT
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.CreatePopupMenu.argtypes = []
user32.CreatePopupMenu.restype = wintypes.HMENU
user32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
user32.AppendMenuW.restype = wintypes.BOOL
user32.DestroyMenu.argtypes = [wintypes.HMENU]
user32.DestroyMenu.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.TrackPopupMenu.argtypes = [
    wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, wintypes.HWND, ctypes.c_void_p,
]
user32.TrackPopupMenu.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL
user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.argtypes = []
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.CloseClipboard.argtypes = []

shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
shell32.Shell_NotifyIconW.restype = wintypes.BOOL
shell32.ShellExecuteW.argtypes = [
    wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR,
    wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_int,
]
shell32.ShellExecuteW.restype = wintypes.HINSTANCE
user32.EnableWindow.argtypes = [wintypes.HWND, wintypes.BOOL]
user32.EnableWindow.restype = wintypes.BOOL


def _enable_dpi_awareness() -> float:
    """开启高分屏 DPI 感知并返回当前系统缩放比例（如 1.0 / 1.25 / 1.5 / 2.0）。"""
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL
        if not user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            user32.SetProcessDPIAware()
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass
    try:
        user32.GetDpiForSystem.argtypes = []
        user32.GetDpiForSystem.restype = wintypes.UINT
        dpi = user32.GetDpiForSystem()
        if dpi >= 96:
            return dpi / 96.0
    except Exception:
        pass
    return 1.0


def allow_firewall_port(port: int) -> bool:
    """通过 UAC 提权执行 netsh，一键放行当前 TCP 端口的公用/专用网络入站规则。"""
    rule_name = f"CYBER-HUD {port}"
    cmd = (
        f'/c netsh advfirewall firewall delete rule name="{rule_name}" >nul 2>&1 & '
        f'netsh advfirewall firewall add rule name="{rule_name}" '
        f'dir=in action=allow protocol=TCP localport={int(port)} profile=any'
    )
    res = shell32.ShellExecuteW(None, "runas", "cmd.exe", cmd, None, SW_HIDE)
    return bool(res and int(res) > 32)


def open_config_editor() -> str:
    """确保同目录存在 config.json 并使用默认编辑器（回退记事本）打开。"""
    try:
        from deck import ensure_config_file
        path = ensure_config_file()
    except Exception:
        base = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
        path = os.path.join(base, "config.json")
    res = shell32.ShellExecuteW(None, "open", path, None, os.path.dirname(path), 1)
    if not (res and int(res) > 32):
        shell32.ShellExecuteW(None, "open", "notepad.exe", f'"{path}"', os.path.dirname(path), 1)
    return path


def focus_existing_instance() -> bool:
    """若已有 CYBER//HUD 正在运行，唤醒其控制窗口并返回 True，防止重复双开。"""
    hwnd = user32.FindWindowW(APP_CLASS_NAME, None)
    if hwnd:
        user32.PostMessageW(hwnd, WM_SHOW_PANEL, 0, 0)
        return True
    return False


def copy_to_clipboard(text: str) -> bool:
    if not text:
        return False
    data = (text + "\0").encode("utf-16-le")
    if not user32.OpenClipboard(None):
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
    finally:
        user32.CloseClipboard()


def _autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{os.path.abspath(sys.executable)}" --autostart'
    pyw = sys.executable.replace("python.exe", "pythonw.exe")
    if not os.path.isfile(pyw):
        pyw = sys.executable
    script = os.path.abspath(os.path.join(os.path.dirname(__file__), "server.py"))
    return f'"{pyw}" "{script}" --tray --autostart'


def is_autostart_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, RUN_NAME)
            return bool(val)
    except OSError:
        return False


def set_autostart(enable: bool) -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if not enable:
                try:
                    winreg.DeleteValue(key, RUN_NAME)
                except FileNotFoundError:
                    pass
                return False
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, _autostart_command())
            return True
    except OSError:
        return is_autostart_enabled()


def toggle_autostart() -> bool:
    return set_autostart(not is_autostart_enabled())


def _build_qr_matrix(url: str):
    if segno is None:
        return None
    qr = segno.make(url, error="m")
    return [list(row) for row in qr.matrix_iter(scale=1, border=3)]


class TrayApp:
    # 左侧原生二维码绘制区域（96 DPI 基准尺寸，运行时按系统 DPI 等比缩放）
    QR_X = 18
    QR_Y = 18
    QR_SIZE = 224

    def __init__(self, port: int, qr_items: list, icon_path: str, on_quit, start_hidden: bool = False, get_qr_items=None):
        self.port = port
        self._get_qr_items = get_qr_items
        # qr_items: [(tag, title, url), ...]
        self.qr_items = qr_items or [("LOCAL", "本机访问", f"http://127.0.0.1:{port}/")]
        self.qr_index = 0
        self.qr_matrices = [_build_qr_matrix(item[2]) for item in self.qr_items]
        self.icon_path = icon_path
        self.on_quit = on_quit
        self.start_hidden = start_hidden
        self._scale = 1.0

        self.hwnd = None
        self.hicon = None
        self.font_title = None
        self.font_body = None
        self.font_small = None
        self.font_mono = None
        self.brush_white = None
        self.brush_black = None
        self.brush_border = None

        self.lbl_qr_cap = None
        self.btn_next_qr = None
        self.edit_urls = None
        self.lbl_feedback = None
        self.chk_autostart = None
        self._tray_added = False
        self._wndproc = WNDPROC(self._handle_msg)
        self._taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")

    def _s(self, px: int) -> int:
        return int(round(px * self._scale))

    def _qr_rect(self) -> RECT:
        x, y, sz = self._s(self.QR_X), self._s(self.QR_Y), self._s(self.QR_SIZE)
        return RECT(x, y, x + sz, y + sz)

    def _format_url_lines(self) -> str:
        url_lines = [f"[{tag}] {url}" for tag, _, url in self.qr_items]
        url_lines.append(f"[LOCAL] http://127.0.0.1:{self.port}/")
        return "\r\n".join(url_lines)

    def _refresh_endpoints(self, notify: bool = False):
        if not self._get_qr_items:
            return
        try:
            new_items = self._get_qr_items() or [("LOCAL", "本机访问", f"http://127.0.0.1:{self.port}/")]
        except Exception:
            return
        prev_url = self.active_item[2] if self.qr_items else ""
        self.qr_items = new_items
        idx = next((i for i, item in enumerate(new_items) if item[2] == prev_url), 0)
        self.qr_index = idx
        self.qr_matrices = [_build_qr_matrix(item[2]) for item in self.qr_items]
        self._refresh_qr_caption()
        if self.edit_urls:
            user32.SetWindowTextW(self.edit_urls, self._format_url_lines())
        if self.btn_next_qr:
            user32.EnableWindow(self.btn_next_qr, len(self.qr_items) > 1)
        if self.hwnd:
            rc = self._qr_rect()
            user32.InvalidateRect(self.hwnd, ctypes.byref(rc), True)
        if notify:
            self._set_feedback(f"✓ 已刷新网络地址（共 {len(self.qr_items)} 个可用入口）")

    @property
    def active_item(self):
        return self.qr_items[self.qr_index]

    def _load_icon(self):
        if self.icon_path and os.path.isfile(self.icon_path):
            ico = user32.LoadImageW(None, self.icon_path, IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE)
            if ico:
                return ico
        return user32.LoadIconW(None, ctypes.cast(IDI_APPLICATION, wintypes.LPCWSTR))

    def _make_font(self, height: int, weight: int, face: str):
        return gdi32.CreateFontW(height, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, 5, 0, face)

    def _add_icon(self):
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self.hicon
        nid.szTip = f"CYBER//HUD 运行中 (:{self.port}) — 点击查看二维码"
        ok = shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
        self._tray_added = bool(ok)

    def _show_balloon(self, title: str, text: str):
        if not self.hwnd or not self._tray_added:
            return
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        nid.uFlags = NIF_INFO
        nid.szInfoTitle = title[:63]
        nid.szInfo = text[:255]
        nid.dwInfoFlags = NIIF_INFO
        shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))

    def _remove_icon(self):
        if not self.hwnd or not self._tray_added:
            return
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self.hwnd
        nid.uID = 1
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
        self._tray_added = False

    def _set_feedback(self, text: str):
        if self.lbl_feedback:
            user32.SetWindowTextW(self.lbl_feedback, text)

    def _refresh_qr_caption(self):
        if self.lbl_qr_cap:
            tag, title, _ = self.active_item
            idx_txt = f" ({self.qr_index + 1}/{len(self.qr_items)})" if len(self.qr_items) > 1 else ""
            user32.SetWindowTextW(self.lbl_qr_cap, f"[{tag}] {title}{idx_txt}")

    def _sync_autostart_checkbox(self):
        if self.chk_autostart:
            state = BST_CHECKED if is_autostart_enabled() else BST_UNCHECKED
            user32.SendMessageW(self.chk_autostart, BM_SETCHECK, state, 0)

    def _show_panel(self):
        if not self.hwnd:
            return
        self._refresh_endpoints(notify=False)
        self._sync_autostart_checkbox()
        user32.ShowWindow(self.hwnd, SW_RESTORE)
        user32.SetForegroundWindow(self.hwnd)
        user32.UpdateWindow(self.hwnd)

    def _hide_to_tray(self):
        if not self.hwnd:
            return
        if self._tray_added:
            user32.ShowWindow(self.hwnd, SW_HIDE)
            self._show_balloon(
                f"CYBER//HUD 仍在后台运行 (:{self.port})",
                "已最小化到右下角系统托盘，点击托盘图标或再次运行程序可打开二维码窗口",
            )
        else:
            user32.ShowWindow(self.hwnd, SW_MINIMIZE)

    def _show_menu(self):
        menu = user32.CreatePopupMenu()
        if not menu:
            return
        try:
            user32.AppendMenuW(menu, MF_STRING | MF_GRAYED, 0, f"CYBER//HUD · 运行中 (:{self.port})")
            user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            user32.AppendMenuW(menu, MF_STRING, ID_SHOW, "打开二维码控制窗口")
            user32.AppendMenuW(menu, MF_STRING, ID_COPY_URL, "复制当前推荐地址")
            user32.AppendMenuW(menu, MF_STRING, ID_REFRESH_NET, "刷新网卡地址 / 二维码")
            user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            user32.AppendMenuW(menu, MF_STRING, ID_FIREWALL, f"一键放行防火墙 (:{self.port})")
            user32.AppendMenuW(menu, MF_STRING, ID_EDIT_CONFIG, "编辑快捷键配置 (config.json)")
            user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            auto_flags = MF_STRING | (MF_CHECKED if is_autostart_enabled() else 0)
            user32.AppendMenuW(menu, auto_flags, ID_AUTOSTART, "开机自动启动")
            user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            user32.AppendMenuW(menu, MF_STRING, ID_QUIT, "停止服务并退出")

            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            user32.SetForegroundWindow(self.hwnd)
            user32.TrackPopupMenu(menu, TPM_LEFTALIGN | TPM_BOTTOMALIGN | TPM_RIGHTBUTTON, pt.x, pt.y, 0, self.hwnd, None)
            user32.PostMessageW(self.hwnd, 0, 0, 0)
        finally:
            user32.DestroyMenu(menu)

    def _paint_qr(self, hdc):
        box = self._qr_rect()
        qx, qy, qsz = box.left, box.top, box.right - box.left
        user32.FillRect(hdc, ctypes.byref(box), self.brush_white)
        user32.FrameRect(hdc, ctypes.byref(box), self.brush_border)

        mat = self.qr_matrices[self.qr_index]
        if not mat:
            return
        n = len(mat)
        cell = max(1, (qsz - self._s(8)) // n)
        ox = qx + (qsz - cell * n) // 2
        oy = qy + (qsz - cell * n) // 2

        rc = RECT()
        for r, row in enumerate(mat):
            top = oy + r * cell
            bot = top + cell
            for c, val in enumerate(row):
                if val:
                    rc.left = ox + c * cell
                    rc.top = top
                    rc.right = rc.left + cell
                    rc.bottom = bot
                    user32.FillRect(hdc, ctypes.byref(rc), self.brush_black)

    def _build_controls(self, hinst):
        s = self._s
        self.font_title = self._make_font(-s(16), 700, "Microsoft YaHei UI")
        self.font_body = self._make_font(-s(13), 400, "Microsoft YaHei UI")
        self.font_small = self._make_font(-s(12), 400, "Microsoft YaHei UI")
        self.font_mono = self._make_font(-s(12), 400, "Consolas")

        def add(cls, text, style, x, y, w, h, cid=0, ex=0, font=None):
            ctrl = user32.CreateWindowExW(
                ex, cls, text, WS_CHILD | WS_VISIBLE | style,
                s(x), s(y), s(w), s(h), self.hwnd, ctypes.c_void_p(cid) if cid else None, hinst, None,
            )
            if ctrl and font:
                user32.SendMessageW(ctrl, WM_SETFONT, font, 1)
            return ctrl

        # 左侧二维码下方标签 + 切换/刷新按钮
        self.lbl_qr_cap = add("STATIC", "", 0, 18, 248, 224, 20, font=self.font_small)
        self._refresh_qr_caption()

        self.btn_next_qr = add("BUTTON", "切换二维码", BS_PUSHBUTTON | WS_TABSTOP, 18, 272, 118, 30, ID_NEXT_QR, font=self.font_body)
        user32.EnableWindow(self.btn_next_qr, len(self.qr_items) > 1)
        add("BUTTON", "刷新地址", BS_PUSHBUTTON | WS_TABSTOP, 142, 272, 100, 30, ID_REFRESH_NET, font=self.font_body)

        # 右侧状态与操作区
        rx = 260
        rw = 312
        add("STATIC", f"● CYBER//HUD 运行中（端口 {self.port}）", 0, rx, 16, rw, 24, font=self.font_title)
        add("STATIC", "手机连电脑热点或同一 Wi-Fi，直接扫左侧二维码：", 0, rx, 44, rw, 18, font=self.font_small)

        self.edit_urls = add(
            "EDIT", self._format_url_lines(),
            ES_MULTILINE | ES_READONLY | ES_AUTOHSCROLL | WS_BORDER,
            rx, 66, rw, 74, ex=WS_EX_CLIENTEDGE, font=self.font_mono,
        )

        add("BUTTON", "复制当前二维码地址", BS_DEFPUSHBUTTON | WS_TABSTOP, rx, 148, 152, 30, ID_COPY_URL, font=self.font_body)
        add("BUTTON", "复制本机预览地址", BS_PUSHBUTTON | WS_TABSTOP, rx + 160, 148, 152, 30, ID_COPY_LOCAL, font=self.font_body)

        add("BUTTON", "一键放行防火墙", BS_PUSHBUTTON | WS_TABSTOP, rx, 184, 152, 30, ID_FIREWALL, font=self.font_body)
        add("BUTTON", "编辑按键配置", BS_PUSHBUTTON | WS_TABSTOP, rx + 160, 184, 152, 30, ID_EDIT_CONFIG, font=self.font_body)

        self.chk_autostart = add("BUTTON", "开机自动启动（静默驻留托盘）", BS_AUTOCHECKBOX | WS_TABSTOP, rx, 222, rw, 22, ID_AUTOSTART, font=self.font_body)
        self._sync_autostart_checkbox()

        add("BUTTON", "最小化到托盘", BS_PUSHBUTTON | WS_TABSTOP, rx, 250, 152, 30, ID_MIN_TRAY, font=self.font_body)
        add("BUTTON", "停止服务并退出", BS_PUSHBUTTON | WS_TABSTOP, rx + 160, 250, 152, 30, ID_QUIT, font=self.font_body)

        self.lbl_feedback = add(
            "STATIC",
            "提示：同局域网若连不上，点「一键放行防火墙」。点 × 隐藏到托盘。",
            0, rx, 286, rw, 36, font=self.font_small,
        )

    def _handle_msg(self, hwnd, msg, wparam, lparam):
        if msg == self._taskbar_created and self._taskbar_created:
            self._add_icon()
            return 0
        if msg == WM_PAINT:
            ps = PAINTSTRUCT()
            hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
            if hdc:
                try:
                    self._paint_qr(hdc)
                finally:
                    user32.EndPaint(hwnd, ctypes.byref(ps))
            return 0
        if msg == WM_SHOW_PANEL:
            self._show_panel()
            return 0
        if msg == WM_TRAY:
            event = lparam & 0xFFFF
            if event in (WM_LBUTTONUP, WM_LBUTTONDBLCLK, NIN_BALLOONUSERCLICK):
                self._show_panel()
            elif event == WM_RBUTTONUP:
                self._show_menu()
            return 0
        if msg == WM_COMMAND:
            cmd = wparam & 0xFFFF
            if cmd == ID_SHOW:
                self._show_panel()
            elif cmd == ID_NEXT_QR:
                self.qr_index = (self.qr_index + 1) % len(self.qr_items)
                self._refresh_qr_caption()
                qr_rc = self._qr_rect()
                user32.InvalidateRect(hwnd, ctypes.byref(qr_rc), True)
                self._set_feedback(f"已切换二维码：{self.active_item[2]}")
            elif cmd == ID_REFRESH_NET:
                self._refresh_endpoints(notify=True)
            elif cmd == ID_FIREWALL:
                if allow_firewall_port(self.port):
                    self._set_feedback(f"✓ 已请求放行端口 {self.port}（请在管理员弹窗点「是」）")
                else:
                    self._set_feedback("已取消或未能启动管理员提权窗口")
            elif cmd == ID_EDIT_CONFIG:
                cfg_path = open_config_editor()
                self._set_feedback(f"✓ 已打开配置文件（保存后自动热生效）：{os.path.basename(cfg_path)}")
            elif cmd == ID_COPY_URL:
                url = self.active_item[2]
                if copy_to_clipboard(url):
                    self._set_feedback(f"✓ 已复制：{url}")
            elif cmd == ID_COPY_LOCAL:
                url = f"http://127.0.0.1:{self.port}/"
                if copy_to_clipboard(url):
                    self._set_feedback(f"✓ 已复制本机预览地址：{url}（粘贴到浏览器即可）")
            elif cmd == ID_AUTOSTART:
                enabled = toggle_autostart()
                self._sync_autostart_checkbox()
                self._set_feedback("✓ 已开启开机自动启动（登录 Windows 后静默驻留托盘）" if enabled else "已关闭开机自动启动")
            elif cmd == ID_MIN_TRAY:
                self._hide_to_tray()
            elif cmd == ID_QUIT:
                self._remove_icon()
                user32.DestroyWindow(hwnd)
            return 0
        if msg == WM_CLOSE:
            self._hide_to_tray()
            return 0
        if msg == WM_DESTROY:
            self._remove_icon()
            for obj in (self.font_title, self.font_body, self.font_small, self.font_mono,
                        self.brush_white, self.brush_black, self.brush_border):
                if obj:
                    gdi32.DeleteObject(obj)
            if self.on_quit:
                self.on_quit()
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def run(self):
        self._scale = _enable_dpi_awareness()
        ole32.CoInitialize(None)
        hinst = kernel32.GetModuleHandleW(None)
        self.hicon = self._load_icon()
        self.brush_white = gdi32.CreateSolidBrush(0x00FFFFFF)
        self.brush_black = gdi32.CreateSolidBrush(0x000B0705)
        self.brush_border = gdi32.CreateSolidBrush(0x00B8B8B8)

        wc = WNDCLASSW()
        wc.lpfnWndProc = self._wndproc
        wc.hInstance = hinst
        wc.hIcon = self.hicon
        wc.hCursor = user32.LoadCursorW(None, ctypes.cast(IDC_ARROW, wintypes.LPCWSTR))
        wc.hbrBackground = wintypes.HBRUSH(COLOR_BTNFACE + 1)
        wc.lpszClassName = APP_CLASS_NAME
        user32.RegisterClassW(ctypes.byref(wc))

        win_w, win_h = self._s(606), self._s(376)
        scr_w = user32.GetSystemMetrics(SM_CXSCREEN) or 1280
        scr_h = user32.GetSystemMetrics(SM_CYSCREEN) or 720
        pos_x = max(40, (scr_w - win_w) // 2)
        pos_y = max(40, (scr_h - win_h) // 2)

        style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX
        self.hwnd = user32.CreateWindowExW(
            0, APP_CLASS_NAME, f"CYBER//HUD 副屏服务端 — 运行中 (:{self.port})",
            style, pos_x, pos_y, win_w, win_h, None, None, hinst, None,
        )
        self._build_controls(hinst)
        self._add_icon()

        if not self.start_hidden:
            self._show_panel()

        msg = MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
