"""副屏仪表盘：内置采集线程 + 静态服务 + 扫码直连页 + Windows 系统托盘。

用法:
  python server.py [port] [host] [--tray] [--no-tray] [--open-qr] [--autostart]
  cyber-hud.exe [port] [host] [--no-tray] [--autostart]

默认监听 0.0.0.0:8848（若端口被占用则自动顺延至下一个可用端口），支持：
  - 手机连电脑移动热点 / 同局域网 Wi-Fi 扫码直连（http://127.0.0.1:<端口>/connect）
  - USB 数据线 `adb reverse tcp:<端口> tcp:<端口>` 访问（http://127.0.0.1:<端口>/）
"""

import html
import io
import json
import os
import socket
import sys
import threading
import time
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from deck import DeckManager, get_clipboard_text, set_clipboard_text
from metrics import Collector

try:
    import segno
except ImportError:
    segno = None


def _bundle_dir():
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
    return os.path.dirname(os.path.abspath(__file__))


def _resolve_root():
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        if os.path.isfile(os.path.join(exe_dir, "index.html")):
            return exe_dir
        return _bundle_dir()
    return os.path.dirname(os.path.abspath(__file__))


def _parse_args(argv):
    opts = {
        "port": 8848,
        "host": "0.0.0.0",
        "tray": getattr(sys, "frozen", False),
        "open_qr": False,
        "autostart": False,
    }
    pos = []
    for arg in argv:
        if arg == "--tray":
            opts["tray"] = True
        elif arg == "--no-tray":
            opts["tray"] = False
        elif arg == "--open-qr":
            opts["open_qr"] = True
        elif arg == "--autostart":
            opts["autostart"] = True
        elif not arg.startswith("-"):
            pos.append(arg)
    if len(pos) >= 1:
        try:
            opts["port"] = int(pos[0])
        except ValueError:
            pass
    if len(pos) >= 2:
        opts["host"] = pos[1]
    return opts


class NoticeBox:
    """线程安全的本地通知槽（POST /api/notify 推送，自动随 /api/metrics 下发到副屏）。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._seq = 0
        self._item = None

    def push(self, title: str, msg: str, level: str = "info", ttl: int = 15) -> dict:
        lvl = str(level or "info").strip().lower()
        if lvl not in ("info", "ok", "warn", "alert"):
            lvl = "info"
        ttl_s = max(3, min(300, int(ttl or 15)))
        now = time.time()
        with self._lock:
            self._seq += 1
            self._item = {
                "id": self._seq,
                "title": str(title or "SYSTEM NOTICE").strip()[:60] or "SYSTEM NOTICE",
                "msg": str(msg or "").strip()[:280],
                "level": lvl,
                "ttl": ttl_s,
                "ts": time.strftime("%H:%M:%S"),
                "_exp": now + ttl_s,
            }
            return {k: v for k, v in self._item.items() if not k.startswith("_")}

    def clear(self):
        with self._lock:
            self._item = None

    def current(self):
        now = time.time()
        with self._lock:
            if not self._item:
                return None
            if now >= self._item["_exp"]:
                self._item = None
                return None
            return {k: v for k, v in self._item.items() if not k.startswith("_")}


APP_VER = "2.1.0"
ROOT = _resolve_root()
BUNDLE = _bundle_dir()
notice_box = NoticeBox()
collector = Collector(interval=1.2, app_ver=APP_VER, notice_getter=notice_box.current)
deck_mgr = DeckManager()
ACTIVE_PORT = 8848
ACTIVE_HOST = "0.0.0.0"


def _lan_ips():
    ips = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith(("127.", "169.254.")) and ip not in ips:
                ips.append(ip)
    except OSError:
        pass
    return ips


def _default_outbound_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return None


def _categorize_endpoints(host, port):
    """返回 [(tag, title, desc, url, primary_flag), ...]"""
    items = []
    if host == "0.0.0.0":
        ips = _lan_ips()
        primary_lan = _default_outbound_ip()
        hotspot = [ip for ip in ips if ip == "192.168.137.1"]
        preferred = [ip for ip in ips if ip == primary_lan and ip not in hotspot]
        others = [ip for ip in ips if ip not in hotspot and ip not in preferred]

        for ip in hotspot:
            items.append(("HOTSPOT", "电脑移动热点（最稳推荐）", "手机连接本机 Windows 移动热点后扫码", f"http://{ip}:{port}/", True))
        for ip in preferred:
            items.append(("WIFI", "同局域网 Wi-Fi", "手机与电脑连同一个路由器时扫码", f"http://{ip}:{port}/", not hotspot))
        for ip in others:
            if not ip.startswith(("172.", "192.168.188.", "192.168.79.")):
                items.append(("LAN", "其他局域网网卡", "备用网卡地址", f"http://{ip}:{port}/", False))
    else:
        items.append(("CUSTOM", "指定监听地址", "当前服务地址", f"http://{host}:{port}/", True))

    if not items:
        items.append(("LOCAL", "本机 / USB 隧道", "通过本机浏览器或 adb reverse 访问", f"http://127.0.0.1:{port}/", True))
    return items


def _qr_svg(url: str) -> str:
    if segno is None:
        return ""
    buf = io.BytesIO()
    qr = segno.make(url, error="m")
    qr.save(buf, kind="svg", xmldecl=False, svgclass="qr-svg", omitsize=True, border=2, dark="#05070B", light="#FFFFFF")
    return buf.getvalue().decode("utf-8")


def _qr_terminal(url: str) -> str:
    if segno is None:
        return ""
    qr = segno.make(url, error="l")
    mat = list(qr.matrix_iter(scale=1, border=1))
    lines = []
    h = len(mat)
    for y in range(0, h, 2):
        top = mat[y]
        bot = mat[y + 1] if y + 1 < h else [0] * len(top)
        row = []
        for t, b in zip(top, bot):
            if t and b:
                row.append(" ")
            elif t and not b:
                row.append("▄")
            elif not t and b:
                row.append("▀")
            else:
                row.append("█")
        lines.append("  " + "".join(row))
    return "\n".join(lines)


def _render_connect_page(host: str, port: int) -> bytes:
    endpoints = _categorize_endpoints(host, port)
    cards_html = []
    for tag, title, desc, url, is_primary in endpoints:
        svg = _qr_svg(url)
        badge_cls = "badge primary" if is_primary else "badge"
        qr_block = f'<div class="qr-box">{svg}</div>' if svg else '<div class="qr-box empty">QR 不可用</div>'
        e_url = html.escape(url)
        cards_html.append(
            f'<section class="card {"is-main" if is_primary else ""}">'
            f'<div class="card-in">'
            f'<div class="card-hd"><span class="{badge_cls}">{html.escape(tag)}</span><span class="title">{html.escape(title)}</span></div>'
            f'{qr_block}'
            f'<div class="url-row"><code class="url">{e_url}</code>'
            f'<button class="btn" type="button" onclick="copyUrl(this, \'{e_url}\')">复制</button></div>'
            f'<p class="desc">{html.escape(desc)}</p>'
            f'</div></section>'
        )
    local_url = f"http://127.0.0.1:{port}/"
    page = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CYBER//HUD · 手机扫码直连</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; min-height: 100vh; background: #04060A; color: #E6FAFF;
    font-family: ui-monospace, "Cascadia Mono", Consolas, "Microsoft YaHei", sans-serif;
    background-image:
      radial-gradient(60% 50% at 15% 15%, rgba(0,240,255,.10), transparent 65%),
      radial-gradient(50% 50% at 85% 85%, rgba(255,42,109,.09), transparent 65%),
      linear-gradient(rgba(0,240,255,.04) 1px, transparent 1px),
      linear-gradient(90deg, rgba(0,240,255,.04) 1px, transparent 1px);
    background-size: 100% 100%, 100% 100%, 32px 32px, 32px 32px;
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    padding: 28px 20px; gap: 22px;
  }}
  .top {{ text-align: center; display: flex; flex-direction: column; align-items: center; gap: 10px; }}
  .deck {{
    background: #FCEE0A; color: #05070B; font-weight: 800; font-size: 13px; letter-spacing: .16em;
    padding: 5px 16px 5px 12px; clip-path: polygon(0 0, 100% 0, calc(100% - 8px) 100%, 0 100%);
    box-shadow: 0 0 14px rgba(252,238,10,.45);
  }}
  h1 {{ margin: 0; font-size: 24px; letter-spacing: .06em; color: #FFF; text-shadow: 0 0 12px rgba(0,240,255,.4); }}
  .sub {{ margin: 0; font-size: 13px; color: #8AB4C9; }}
  .grid {{
    display: flex; flex-wrap: wrap; justify-content: center; gap: 20px; width: 100%; max-width: 820px;
  }}
  .card {{
    width: 310px; padding: 1px;
    background: linear-gradient(135deg, rgba(0,240,255,.5), rgba(0,240,255,.15) 50%, rgba(255,42,109,.4));
    clip-path: polygon(0 0, calc(100% - 12px) 0, 100% 12px, 100% 100%, 12px 100%, 0 calc(100% - 12px));
  }}
  .card.is-main {{
    background: linear-gradient(135deg, rgba(252,238,10,.75), rgba(0,240,255,.45) 55%, rgba(255,42,109,.55));
  }}
  .card-in {{
    background: linear-gradient(180deg, rgba(13,22,35,.97), rgba(6,10,16,.99));
    clip-path: polygon(0 0, calc(100% - 11.5px) 0, 100% 11.5px, 100% 100%, 11.5px 100%, 0 calc(100% - 11.5px));
    padding: 16px; display: flex; flex-direction: column; align-items: center; gap: 12px;
  }}
  .card-hd {{ width: 100%; display: flex; align-items: center; gap: 8px; }}
  .badge {{
    font-size: 10px; font-weight: 700; letter-spacing: .12em; padding: 2px 7px;
    border: 1px solid rgba(0,240,255,.5); color: #00F0FF; background: rgba(0,240,255,.08);
  }}
  .badge.primary {{ background: #FCEE0A; color: #05070B; border-color: #FCEE0A; }}
  .title {{ font-size: 13px; font-weight: 700; color: #FFF; }}
  .qr-box {{
    background: #FFF; padding: 10px; border-radius: 3px;
    box-shadow: 0 0 18px rgba(0,240,255,.22); line-height: 0;
  }}
  .qr-svg {{ width: 196px; height: 196px; display: block; }}
  .url-row {{ width: 100%; display: flex; gap: 6px; align-items: center; }}
  .url {{
    flex: 1 1 auto; background: rgba(0,240,255,.06); border: 1px solid rgba(0,240,255,.22);
    padding: 6px 8px; font-size: 12px; color: #00F0FF; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }}
  .btn {{
    appearance: none; cursor: pointer; padding: 6px 12px; font-family: inherit; font-size: 12px; font-weight: 700;
    background: rgba(252,238,10,.12); border: 1px solid rgba(252,238,10,.55); color: #FCEE0A;
  }}
  .btn:hover {{ background: #FCEE0A; color: #05070B; }}
  .desc {{ margin: 0; font-size: 11.5px; color: #8AB4C9; text-align: center; }}
  .tips {{
    max-width: 640px; text-align: center; font-size: 12px; color: #6F95AA; line-height: 1.7;
    border-top: 1px solid rgba(0,240,255,.16); padding-top: 14px;
  }}
  .tips a {{ color: #00F0FF; text-decoration: none; border-bottom: 1px dashed rgba(0,240,255,.5); }}
</style>
</head>
<body>
  <div class="top">
    <span class="deck">CYBER//HUD · V{APP_VER}</span>
    <h1>手机扫码直连电脑状态副屏</h1>
    <p class="sub">服务已运行在端口 {port} · 关闭本页面不影响后台服务（可在右下角系统托盘管理）</p>
  </div>
  <div class="grid">{''.join(cards_html)}</div>
  <div class="tips">
    手机扫码打开后，点右上角 <b>⛶</b> 一键全屏横屏，点左上角 <b>CYBER//HUD</b> 徽章一键切换 4 套赛博配色。<br>
    首次在局域网/热点连接若无法打开，请确认 Windows 防火墙已勾选允许「专用 + 公用网络」。<br>
    <a href="{html.escape(local_url)}">→ 在当前电脑浏览器直接预览仪表盘</a>
  </div>
<script>
function copyUrl(btn, txt) {{
  if (navigator.clipboard) {{
    navigator.clipboard.writeText(txt).then(function() {{
      btn.textContent = '已复制';
      setTimeout(function() {{ btn.textContent = '复制'; }}, 1500);
    }});
  }}
}}
</script>
</body>
</html>"""
    return page.encode("utf-8")


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def _send_json(self, code: int, obj: dict):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/api/metrics", "/api/metrics/"):
            body = collector.snapshot_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if path in ("/api/deck", "/api/deck/"):
            self._send_json(200, deck_mgr.state())
            return
        if path in ("/api/clipboard", "/api/clipboard/"):
            pin = self.headers.get("X-Cyber-Pin", "")
            if not deck_mgr.check_pin(pin):
                self._send_json(403, {"ok": False, "pinRequired": True, "msg": "需要正确的 PIN 码"})
                return
            self._send_json(200, {"ok": True, "text": get_clipboard_text()})
            return
        if path in ("/api/notify", "/api/notify/"):
            self._send_json(200, {"ok": True, "notice": notice_box.current()})
            return
        if path in ("/connect", "/connect/", "/qr"):
            body = _render_connect_page(ACTIVE_HOST, ACTIVE_PORT)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if path in ("/", ""):
            self.path = "/index.html"
        super().do_GET()

    def _read_body_json(self):
        length = min(131072, int(self.headers.get("Content-Length", "0") or 0))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        text = raw.decode("utf-8", errors="replace").strip()
        if not text:
            return {}
        try:
            return json.loads(text)
        except Exception:
            return {"_raw": text}

    def _is_local_client(self) -> bool:
        try:
            ip = self.client_address[0]
            return ip in ("127.0.0.1", "::1", "localhost")
        except Exception:
            return False

    def do_POST(self):
        path = self.path.split("?")[0]
        if path in ("/api/notify", "/api/notify/"):
            if not self._is_local_client():
                pin = self.headers.get("X-Cyber-Pin", "")
                if not deck_mgr.check_pin(pin):
                    self._send_json(403, {"ok": False, "pinRequired": True, "msg": "需要正确的 PIN 码"})
                    return
            payload = self._read_body_json()
            if not isinstance(payload, dict):
                payload = {"msg": str(payload)}
            msg = payload.get("msg") or payload.get("message") or payload.get("text") or payload.get("_raw") or ""
            title = payload.get("title") or "SYSTEM NOTICE"
            level = payload.get("level") or "info"
            ttl = payload.get("ttl") or 15
            if not str(msg).strip():
                self._send_json(400, {"ok": False, "msg": "missing msg"})
                return
            try:
                ttl_int = int(ttl)
            except Exception:
                ttl_int = 15
            item = notice_box.push(title=title, msg=msg, level=level, ttl=ttl_int)
            collector.refresh_notice()
            self._send_json(200, {"ok": True, "notice": item})
            return

        if path in ("/api/notify/clear", "/api/notify/clear/"):
            notice_box.clear()
            collector.refresh_notice()
            self._send_json(200, {"ok": True})
            return

        if path in ("/api/clipboard", "/api/clipboard/"):
            pin = self.headers.get("X-Cyber-Pin", "")
            if not deck_mgr.check_pin(pin):
                self._send_json(403, {"ok": False, "pinRequired": True, "msg": "需要正确的 PIN 码"})
                return
            payload = self._read_body_json()
            if not isinstance(payload, dict) or ("text" not in payload and "_raw" not in payload):
                self._send_json(400, {"ok": False, "msg": "missing text"})
                return
            txt = payload["text"] if "text" in payload else payload.get("_raw", "")
            ok = set_clipboard_text(txt)
            self._send_json(200 if ok else 500, {"ok": ok, "msg": "已发送到电脑剪贴板" if ok else "写入剪贴板失败"})
            return

        if path not in ("/api/deck/action", "/api/deck/action/"):
            self._send_json(404, {"ok": False, "msg": "not found"})
            return
        pin = self.headers.get("X-Cyber-Pin", "")
        if not deck_mgr.check_pin(pin):
            self._send_json(403, {"ok": False, "pinRequired": True, "msg": "需要正确的 PIN 码"})
            return
        try:
            length = min(65536, int(self.headers.get("Content-Length", "0") or 0))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send_json(400, {"ok": False, "msg": "bad json"})
            return
        res = deck_mgr.execute(payload)
        self._send_json(200 if res.get("ok") else 400, res)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        super().end_headers()

    def log_message(self, fmt, *args):
        pass


class Server(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def _bind_server(host, start_port, max_tries=20):
    last_err = None
    for port in range(start_port, start_port + max_tries):
        try:
            return Server((host, port), Handler), port
        except OSError as exc:
            last_err = exc
    raise last_err


def _print_banner(host, port, default_port, endpoints):
    if sys.stdout is None:
        return
    print("=" * 56, flush=True)
    print(f"  CYBER//HUD V{APP_VER} 电脑状态副屏服务端已启动", flush=True)
    print("=" * 56, flush=True)
    if port != default_port:
        print(f"  [提示] 端口 {default_port} 已被占用，已自动切换至端口 {port}", flush=True)
        print("-" * 56, flush=True)
    print(f"  本机预览 / USB 隧道 : http://127.0.0.1:{port}/", flush=True)
    print(f"  浏览器高清二维码页  : http://127.0.0.1:{port}/connect", flush=True)
    for tag, title, _, url, _ in endpoints:
        print(f"  [{tag:<7}] {title}: {url}", flush=True)
    primary_url = endpoints[0][3] if endpoints else f"http://127.0.0.1:{port}/"
    qr_txt = _qr_terminal(primary_url)
    if qr_txt:
        print("-" * 56, flush=True)
        print(f"  手机扫码直连 ({primary_url}) :", flush=True)
        print(qr_txt, flush=True)
    print("-" * 56, flush=True)
    print("  按 Ctrl+C 停止服务", flush=True)
    print("=" * 56, flush=True)


def main():
    global ACTIVE_PORT, ACTIVE_HOST
    opts = _parse_args(sys.argv[1:])

    if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    if opts["tray"] and os.name == "nt":
        from tray import TrayApp, focus_existing_instance

        if not opts["autostart"] and focus_existing_instance():
            return

    collector.start()
    try:
        httpd, port = _bind_server(opts["host"], opts["port"])
    except Exception as exc:
        if sys.stdout is not None:
            print(f"[错误] 启动失败: {exc}", flush=True)
        sys.exit(1)

    ACTIVE_PORT = port
    ACTIVE_HOST = opts["host"]
    endpoints = _categorize_endpoints(ACTIVE_HOST, ACTIVE_PORT)
    primary_url = endpoints[0][3] if endpoints else f"http://127.0.0.1:{port}/"

    if opts["tray"] and os.name == "nt":
        from tray import TrayApp

        server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        server_thread.start()

        icon_path = os.path.join(BUNDLE, "cyber-hud.ico")
        if not os.path.isfile(icon_path):
            icon_path = os.path.join(ROOT, "cyber-hud.ico")

        def get_qr_items():
            eps = _categorize_endpoints(ACTIVE_HOST, ACTIVE_PORT)
            return [(tag, title, url) for tag, title, _, url, _ in eps]

        qr_items = get_qr_items()

        def shutdown():
            threading.Thread(target=httpd.shutdown, daemon=True).start()

        app = TrayApp(
            port=port,
            qr_items=qr_items,
            icon_path=icon_path,
            on_quit=shutdown,
            start_hidden=opts["autostart"],
            get_qr_items=get_qr_items,
        )
        app.run()
        httpd.server_close()
    else:
        with httpd:
            _print_banner(ACTIVE_HOST, port, opts["port"], endpoints)
            if opts["open_qr"]:
                webbrowser.open(f"http://127.0.0.1:{port}/connect")
            try:
                httpd.serve_forever()
            except KeyboardInterrupt:
                if sys.stdout is not None:
                    print("\n服务已停止。", flush=True)


if __name__ == "__main__":
    main()
