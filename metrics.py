"""Windows 运行状态采集（纯 ctypes，不依赖 WMI / psutil / PowerShell）。

采集项：CPU 总占用 + 每核占用、内存、各磁盘、网络收发速率、GPU（nvidia-smi）、CPU 占用 Top 进程。
这些 API 在普通用户权限下即可读取，且不受系统语言影响。
"""

import ctypes
import json
import os
import subprocess
import threading
import time
from ctypes import wintypes

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
psapi = ctypes.WinDLL("psapi", use_last_error=True)
iphlpapi = ctypes.WinDLL("iphlpapi", use_last_error=True)
try:
    ntdll = ctypes.WinDLL("ntdll")
except OSError:
    ntdll = None


class FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class SYSTEM_PROCESSOR_PERFORMANCE_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("IdleTime", ctypes.c_longlong),
        ("KernelTime", ctypes.c_longlong),
        ("UserTime", ctypes.c_longlong),
        ("DpcTime", ctypes.c_longlong),
        ("InterruptTime", ctypes.c_longlong),
        ("InterruptCount", wintypes.ULONG),
    ]


class MIB_IFROW(ctypes.Structure):
    _fields_ = [
        ("wszName", wintypes.WCHAR * 256),
        ("dwIndex", wintypes.DWORD),
        ("dwType", wintypes.DWORD),
        ("dwMtu", wintypes.DWORD),
        ("dwSpeed", wintypes.DWORD),
        ("dwPhysAddrLen", wintypes.DWORD),
        ("bPhysAddr", ctypes.c_ubyte * 8),
        ("dwAdminStatus", wintypes.DWORD),
        ("dwOperStatus", wintypes.DWORD),
        ("dwLastChange", wintypes.DWORD),
        ("dwInOctets", wintypes.DWORD),
        ("dwInUcastPkts", wintypes.DWORD),
        ("dwInNUcastPkts", wintypes.DWORD),
        ("dwInDiscards", wintypes.DWORD),
        ("dwInErrors", wintypes.DWORD),
        ("dwInUnknownProtos", wintypes.DWORD),
        ("dwOutOctets", wintypes.DWORD),
        ("dwOutUcastPkts", wintypes.DWORD),
        ("dwOutNUcastPkts", wintypes.DWORD),
        ("dwOutDiscards", wintypes.DWORD),
        ("dwOutErrors", wintypes.DWORD),
        ("dwOutQLen", wintypes.DWORD),
        ("dwDescrLen", wintypes.DWORD),
        ("bDescr", ctypes.c_ubyte * 256),
    ]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


IF_TYPE_ETHERNET = 6
IF_TYPE_IEEE80211 = 71
IF_TYPE_LOOPBACK = 24
IF_TYPE_TUNNEL = 131

CPU_COUNT = kernel32.GetActiveProcessorCount(0xFFFF) or (os.cpu_count() or 1)
_SMI_CANDIDATES = [
    "nvidia-smi",
    r"C:\Windows\System32\nvidia-smi.exe",
    r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe",
]


def _ft_to_int(ft):
    return (ft.dwHighDateTime << 32) | ft.dwLowDateTime


def _cpu_model():
    try:
        import winreg

        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
        )
        name, _ = winreg.QueryValueEx(key, "ProcessorNameString")
        return " ".join(str(name).split())
    except Exception:
        return "CPU"


def _collect_cpu_times():
    """返回 (total_pct, [每核 pct]) 的原始计数，供差分使用。"""
    idle, kern, user = FILETIME(), FILETIME(), FILETIME()
    kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(user))
    total = (_ft_to_int(kern) + _ft_to_int(user), _ft_to_int(idle))
    return total


def _per_core_times():
    if ntdll is None:
        return []
    size = ctypes.sizeof(SYSTEM_PROCESSOR_PERFORMANCE_INFORMATION)
    buf = (SYSTEM_PROCESSOR_PERFORMANCE_INFORMATION * CPU_COUNT)()
    ret = wintypes.ULONG(0)
    status = ntdll.NtQuerySystemInformation(8, ctypes.byref(buf), size * CPU_COUNT, ctypes.byref(ret))
    if status != 0:
        return []
    out = []
    for i in range(CPU_COUNT):
        e = buf[i]
        idle = e.IdleTime
        total = e.KernelTime + e.UserTime
        out.append((total, idle))
    return out


def _cpu_pct(prev, cur):
    if not prev:
        return 0
    dt = cur[0] - prev[0]
    di = cur[1] - prev[1]
    if dt <= 0:
        return 0
    return max(0, min(100, round(100 * (1 - di / dt))))


def _memory():
    st = MEMORYSTATUSEX()
    st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
    total = st.ullTotalPhys / 1024 ** 3
    avail = st.ullAvailPhys / 1024 ** 3
    used = total - avail
    return {
        "total": round(total, 1),
        "used": round(used, 1),
        "pct": int(round(used / total * 100)) if total else 0,
    }


def _disks():
    out = []
    buf = ctypes.create_unicode_buffer(512)
    n = kernel32.GetLogicalDriveStringsW(512, buf)
    if not n:
        return out
    for drive in buf[:n].split("\x00"):
        if not drive:
            continue
        if kernel32.GetDriveTypeW(drive) != 3:  # DRIVE_FIXED
            continue
        free = ctypes.c_ulonglong(0)
        total = ctypes.c_ulonglong(0)
        if not kernel32.GetDiskFreeSpaceExW(drive, ctypes.byref(free), ctypes.byref(total), None):
            continue
        if not total.value:
            continue
        t = total.value / 1024 ** 3
        f = free.value / 1024 ** 3
        out.append(
            {
                "name": drive.rstrip("\\"),
                "total": round(t, 1),
                "free": round(f, 1),
                "pct": int(round((t - f) / t * 100)),
            }
        )
    return out


IF_OPER_OPERATIONAL = 5  # MIB_IFROW.dwOperStatus 用的是 INTERNAL_IF_OPER_STATUS，5 才是"工作正常"


def _if_stats():
    """挑出流量最大的那块活动网卡，返回 (index, rx, tx)。

    同一块物理网卡在 GetIfTable 里会出现多行（IPv4/IPv6/不同绑定），累加会重复计数，
    而且累加值很快突破 32 位导致差分失真，所以只取一块网卡的计数。
    """
    size = wintypes.ULONG(0)
    # 第一次调用只用来取所需缓冲区大小，返回 ERROR_INSUFFICIENT_BUFFER(122) 属正常
    iphlpapi.GetIfTable(None, ctypes.byref(size), True)
    if size.value == 0:
        return 0, 0, 0
    buf = ctypes.create_string_buffer(size.value)
    if iphlpapi.GetIfTable(buf, ctypes.byref(size), True) != 0:
        return 0, 0, 0
    n = ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD))[0]
    row_size = ctypes.sizeof(MIB_IFROW)
    base = ctypes.addressof(buf) + ctypes.sizeof(wintypes.DWORD)
    best = None
    for i in range(n):
        row = MIB_IFROW.from_address(base + i * row_size)
        if row.dwOperStatus != IF_OPER_OPERATIONAL:
            continue
        if row.dwType not in (IF_TYPE_ETHERNET, IF_TYPE_IEEE80211):
            continue
        total = row.dwInOctets + row.dwOutOctets
        if best is None or total > best[1]:
            best = (row.dwIndex, total, row.dwInOctets, row.dwOutOctets)
    if best is None:
        return 0, 0, 0
    return best[0], best[2], best[3]


def _wrap_delta(cur, prev):
    if prev is None:
        return 0
    if cur >= prev:
        return cur - prev
    return (cur + 2 ** 32) - prev


def _gpu():
    for exe in _SMI_CANDIDATES:
        try:
            r = subprocess.run(
                [
                    exe,
                    "--query-gpu=name,utilization.gpu,memory.used,memory.total,"
                    "temperature.gpu,fan.speed,power.draw",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=3,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            line = (r.stdout or "").strip().splitlines()
            if not line:
                continue
            p = [x.strip() for x in line[0].split(",")]
            if len(p) < 5:
                continue

            def num(v, cast=float, default=0):
                try:
                    return cast(v)
                except Exception:
                    return default

            return {
                "name": p[0],
                "util": num(p[1], int),
                "memUsed": num(p[2]),
                "memTot": num(p[3]),
                "temp": num(p[4], int),
                "fan": num(p[5] if len(p) > 5 else "", int),
                "power": round(num(p[6] if len(p) > 6 else ""), 0),
            }
        except Exception:
            continue
    return None


def _proc_snapshot():
    """{pid: (exe_name, total_cpu_100ns, working_set_bytes)}"""
    snapshot = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if snapshot == ctypes.c_void_p(-1).value:
        return {}
    entry = PROCESSENTRY32W()
    entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
    out = {}
    try:
        ok = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok:
            pid = entry.th32ProcessID
            if pid and pid != os.getpid():
                handle = kernel32.OpenProcess(0x1000 | 0x0010, False, pid)  # QUERY_LIMITED_INFORMATION | VM_READ
                if handle:
                    try:
                        c, e, k, u = FILETIME(), FILETIME(), FILETIME(), FILETIME()
                        if kernel32.GetProcessTimes(
                            handle, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)
                        ):
                            cpu = _ft_to_int(k) + _ft_to_int(u)
                            pmc = PROCESS_MEMORY_COUNTERS()
                            pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
                            ws = 0
                            if psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
                                ws = pmc.WorkingSetSize
                            out[pid] = (entry.szExeFile, cpu, ws)
                    finally:
                        kernel32.CloseHandle(handle)
            ok = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    return out


class Collector(threading.Thread):
    """后台采集线程，结果放在 self.data，供 HTTP 层读取。"""

    def __init__(self, interval=1.2):
        super().__init__(daemon=True)
        self.interval = interval
        self.data = {"ok": False, "ts": "", "cpu": {"name": _cpu_model(), "total": 0, "cores": []}}
        self._lock = threading.Lock()
        self._prev_cpu = None
        self._prev_cores = None
        self._prev_net = None
        self._prev_proc = None
        self._prev_proc_t = None
        self._gpu_cache = None
        self._gpu_tick = 0
        self.started = time.time()

    def snapshot(self):
        with self._lock:
            return json.loads(json.dumps(self.data))

    def run(self):
        while True:
            t0 = time.time()
            try:
                self._tick()
            except Exception as exc:  # 采集异常不能中断服务
                with self._lock:
                    self.data["error"] = f"{type(exc).__name__}: {exc}"
            spent = time.time() - t0
            time.sleep(max(0.15, self.interval - spent))

    def _tick(self):
        now = time.time()

        cur_cpu = _collect_cpu_times()
        cur_cores = _per_core_times()
        cpu_total = _cpu_pct(self._prev_cpu, cur_cpu)
        cores = [_cpu_pct(p, c) for p, c in zip(self._prev_cores or [], cur_cores)] if self._prev_cores else [0] * len(cur_cores)
        self._prev_cpu, self._prev_cores = cur_cpu, cur_cores

        nic_idx, rx_raw, tx_raw = _if_stats()
        dt = max(0.001, now - getattr(self, "_prev_net_t", now))
        if self._prev_net and self._prev_net[0] == nic_idx:
            rx_bps = int(_wrap_delta(rx_raw, self._prev_net[1]) / dt)
            tx_bps = int(_wrap_delta(tx_raw, self._prev_net[2]) / dt)
        else:
            rx_bps = tx_bps = 0
        self._prev_net = (nic_idx, rx_raw, tx_raw)
        self._prev_net_t = now

        self._gpu_tick += 1
        if self._gpu_cache is None or self._gpu_tick % 2 == 1:
            self._gpu_cache = _gpu()

        procs = _proc_snapshot()
        top = []
        if self._prev_proc is not None:
            elapsed = max(0.001, now - (self._prev_proc_t or now))
            per = []
            for pid, (name, cpu, ws) in procs.items():
                old = self._prev_proc.get(pid)
                if not old:
                    continue
                pct = (cpu - old[1]) / 10000000.0 / elapsed * 100.0  # 100ns -> 秒
                if pct >= 0.5:
                    per.append((pct, name, ws))
            per.sort(reverse=True)
            seen = set()
            for pct, name, ws in per:
                if name.lower() in seen:
                    continue
                seen.add(name.lower())
                top.append({"name": name, "cpu": int(round(pct)), "mem": int(round(ws / 1024 ** 2))})
                if len(top) >= 5:
                    break
        self._prev_proc, self._prev_proc_t = procs, now

        data = {
            "ok": True,
            "ts": time.strftime("%H:%M:%S"),
            "epochMs": int(now * 1000),
            "uptimeMin": _uptime_min(),
            "cpu": {
                "name": _cpu_model(),
                "total": cpu_total,
                "cores": cores,
                "ghz": _ghz(),
                "count": CPU_COUNT,
            },
            "mem": _memory(),
            "gpu": self._gpu_cache,
            "disks": _disks(),
            "net": {"rx": rx_bps, "tx": tx_bps},
            "top": top,
        }
        with self._lock:
            self.data = data


def _ghz():
    try:
        import winreg

        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
        mhz, _ = winreg.QueryValueEx(key, "~MHz")
        return round(float(mhz) / 1000, 2)
    except Exception:
        return 0


def _uptime_min():
    try:
        return int(kernel32.GetTickCount64() / 60000)
    except Exception:
        return 0


if __name__ == "__main__":
    c = Collector(interval=1.0)
    c.start()
    time.sleep(2.5)
    print(json.dumps(c.snapshot(), ensure_ascii=False, indent=2))
