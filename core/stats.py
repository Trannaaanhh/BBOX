import ctypes
from ctypes import wintypes
import json
import os
import re
import socket
import struct
import subprocess
import threading
import time

import psutil

# PING_TARGET: "192.168.1.1" (LAN router, 1-3ms) | "1.1.1.1" or "8.8.8.8" (Internet, ~30-55ms)
PING_TARGET = "1.1.1.1"
# False: < 1 MB/s -> KB/s, >= 1 MB/s -> MB/s | True: always show MB/s (e.g. 0.07 MB/s)
NET_FORCE_MB = False
# Set True only if LibreHardwareMonitor Remote Web Server (port 8085) is running
ENABLE_LHM_HTTP = False
# Local LibreHardwareMonitor Remote Web Server endpoint (localhost only, never WAN)
LHM_HTTP_URL = "http://127.0.0.1:8085/data.json"
_CREATE_NO_WINDOW = 0x08000000
_LOCAL_OPENER = None
_TEMP_VAL_RE = re.compile(r"(-?\d+(?:[.,]\d+)?)\s*°?\s*C", re.IGNORECASE)


class _ICMP_ECHO_REPLY(ctypes.Structure):
    _fields_ = [
        ("Address", wintypes.DWORD),
        ("Status", wintypes.ULONG),
        ("RoundTripTime", wintypes.ULONG),
        ("DataSize", wintypes.USHORT),
        ("Reserved", wintypes.USHORT),
        ("Data", ctypes.c_void_p),
        ("Options_Ttl", ctypes.c_ubyte),
        ("Options_Tos", ctypes.c_ubyte),
        ("Options_Flags", ctypes.c_ubyte),
        ("Options_OptionsSize", ctypes.c_ubyte),
        ("Options_OptionsData", ctypes.c_void_p),
    ]


class _IcmpPinger:
    """In-process Windows ICMP ping via iphlpapi.dll (zero ping.exe subprocess)."""

    def __init__(self, target):
        self._target = target
        self._dest_addr = None
        self._handle = None
        self._iphlpapi = None
        self._payload = b"bbox"
        self._reply_buf = ctypes.create_string_buffer(ctypes.sizeof(_ICMP_ECHO_REPLY) + 64)

    def _init(self):
        if os.name != "nt":
            return False
        if self._handle is not None:
            return True
        try:
            ip_bytes = socket.inet_aton(socket.gethostbyname(self._target))
            self._dest_addr = struct.unpack("<I", ip_bytes)[0]
            iphlpapi = ctypes.windll.iphlpapi
            iphlpapi.IcmpCreateFile.argtypes = []
            iphlpapi.IcmpCreateFile.restype = ctypes.c_void_p
            iphlpapi.IcmpCloseHandle.argtypes = [ctypes.c_void_p]
            iphlpapi.IcmpCloseHandle.restype = wintypes.BOOL
            iphlpapi.IcmpSendEcho.argtypes = [
                ctypes.c_void_p,
                wintypes.DWORD,
                ctypes.c_void_p,
                wintypes.WORD,
                ctypes.c_void_p,
                ctypes.c_void_p,
                wintypes.DWORD,
                wintypes.DWORD,
            ]
            iphlpapi.IcmpSendEcho.restype = wintypes.DWORD
            handle = iphlpapi.IcmpCreateFile()
            if not handle or handle == ctypes.c_void_p(-1).value:
                return False
            self._iphlpapi = iphlpapi
            self._handle = handle
            return True
        except Exception:
            return False

    def ping_ms(self, timeout_ms=1000):
        if not self._init():
            return None
        try:
            cnt = self._iphlpapi.IcmpSendEcho(
                self._handle,
                self._dest_addr,
                self._payload,
                len(self._payload),
                None,
                self._reply_buf,
                len(self._reply_buf),
                int(timeout_ms),
            )
            if cnt > 0:
                reply = _ICMP_ECHO_REPLY.from_buffer(self._reply_buf)
                if reply.Status == 0:
                    return int(reply.RoundTripTime)
        except Exception:
            self.close()
        return None

    def close(self):
        if self._handle is not None and self._iphlpapi is not None:
            try:
                self._iphlpapi.IcmpCloseHandle(self._handle)
            except Exception:
                pass
        self._handle = None

# PDH constants & structs (in-process Windows thermal zone reader — zero subprocess)
_ERROR_SUCCESS = 0
_PDH_MORE_DATA = 0x800007D2
_PDH_FMT_DOUBLE = 0x00000200
_PDH_PERF_DETAIL_WIZARD = 400


class _PDH_FMT_COUNTERVALUE(ctypes.Structure):
    _fields_ = [
        ("CStatus", wintypes.DWORD),
        ("doubleValue", ctypes.c_double),
    ]


class _PdhThermalReader:
    """Reads Windows Thermal Zone temperature in-process via pdh.dll (no powershell.exe)."""

    def __init__(self):
        self._pdh = None
        self._query = ctypes.c_void_p()
        self._counter = ctypes.c_void_p()
        self._opened = False
        self._last_raw = None

    def _load_pdh(self):
        if os.name != "nt":
            return False
        if self._pdh is None:
            try:
                pdh = ctypes.windll.pdh
                pdh.PdhOpenQueryW.argtypes = [wintypes.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(ctypes.c_void_p)]
                pdh.PdhOpenQueryW.restype = ctypes.c_uint32
                pdh.PdhAddEnglishCounterW.argtypes = [
                    ctypes.c_void_p,
                    wintypes.LPCWSTR,
                    ctypes.c_size_t,
                    ctypes.POINTER(ctypes.c_void_p),
                ]
                pdh.PdhAddEnglishCounterW.restype = ctypes.c_uint32
                pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
                pdh.PdhCollectQueryData.restype = ctypes.c_uint32
                pdh.PdhGetFormattedCounterValue.argtypes = [
                    ctypes.c_void_p,
                    wintypes.DWORD,
                    ctypes.POINTER(wintypes.DWORD),
                    ctypes.POINTER(_PDH_FMT_COUNTERVALUE),
                ]
                pdh.PdhGetFormattedCounterValue.restype = ctypes.c_uint32
                pdh.PdhCloseQuery.argtypes = [ctypes.c_void_p]
                pdh.PdhCloseQuery.restype = ctypes.c_uint32
                pdh.PdhEnumObjectItemsW.argtypes = [
                    wintypes.LPCWSTR,
                    wintypes.LPCWSTR,
                    wintypes.LPCWSTR,
                    wintypes.LPWSTR,
                    ctypes.POINTER(wintypes.DWORD),
                    wintypes.LPWSTR,
                    ctypes.POINTER(wintypes.DWORD),
                    wintypes.DWORD,
                    wintypes.DWORD,
                ]
                pdh.PdhEnumObjectItemsW.restype = ctypes.c_uint32
                self._pdh = pdh
            except Exception:
                return False
        return True

    def _find_first_instance(self):
        counter_len = wintypes.DWORD(0)
        inst_len = wintypes.DWORD(0)
        status = self._pdh.PdhEnumObjectItemsW(
            None, None, "Thermal Zone Information",
            None, ctypes.byref(counter_len),
            None, ctypes.byref(inst_len),
            _PDH_PERF_DETAIL_WIZARD, 0,
        )
        if status != _PDH_MORE_DATA or inst_len.value == 0:
            return None
        counter_buf = ctypes.create_unicode_buffer(max(1, counter_len.value))
        inst_buf = ctypes.create_unicode_buffer(max(1, inst_len.value))
        status = self._pdh.PdhEnumObjectItemsW(
            None, None, "Thermal Zone Information",
            counter_buf, ctypes.byref(counter_len),
            inst_buf, ctypes.byref(inst_len),
            _PDH_PERF_DETAIL_WIZARD, 0,
        )
        if status != _ERROR_SUCCESS:
            return None
        # Multi-SZ buffer: first non-empty string is the first instance name
        raw_text = ctypes.wstring_at(inst_buf, inst_len.value)
        for item in raw_text.split("\x00"):
            if item:
                return item
        return None

    def open(self):
        if self._opened:
            return True
        if not self._load_pdh():
            return False
        query = ctypes.c_void_p()
        if self._pdh.PdhOpenQueryW(None, 0, ctypes.byref(query)) != _ERROR_SUCCESS:
            return False
        counter = ctypes.c_void_p()
        path = r"\Thermal Zone Information(\_TZ.TZ01)\Temperature"
        status = self._pdh.PdhAddEnglishCounterW(query, path, 0, ctypes.byref(counter))
        if status != _ERROR_SUCCESS:
            first_inst = self._find_first_instance()
            if first_inst:
                path = f"\\Thermal Zone Information({first_inst})\\Temperature"
                status = self._pdh.PdhAddEnglishCounterW(query, path, 0, ctypes.byref(counter))
        if status != _ERROR_SUCCESS:
            self._pdh.PdhCloseQuery(query)
            return False
        self._query = query
        self._counter = counter
        self._opened = True
        return True

    def read(self):
        if not self._opened and not self.open():
            return None
        try:
            if self._pdh.PdhCollectQueryData(self._query) != _ERROR_SUCCESS:
                self.close()
                return None
            val = _PDH_FMT_COUNTERVALUE()
            ctype = wintypes.DWORD(0)
            if self._pdh.PdhGetFormattedCounterValue(
                self._counter, _PDH_FMT_DOUBLE, ctypes.byref(ctype), ctypes.byref(val)
            ) != _ERROR_SUCCESS:
                self.close()
                return None
            raw = float(val.doubleValue)
            self._last_raw = raw
            if 273.0 <= raw <= 400.0:
                c_val = int(round(raw - 273.15))
            elif 20.0 <= raw <= 115.0:
                c_val = int(round(raw))
            else:
                return None
            return c_val if 15 <= c_val <= 115 else None
        except Exception:
            self.close()
            return None

    def close(self):
        if self._opened and self._pdh is not None:
            try:
                self._pdh.PdhCloseQuery(self._query)
            except Exception:
                pass
        self._query = ctypes.c_void_p()
        self._counter = ctypes.c_void_p()
        self._opened = False


def _format_net_rate(kbps, force_mb=NET_FORCE_MB):
    """Format kilobits/sec into human-readable KB/s or MB/s."""
    val = max(0.0, float(kbps or 0.0))
    kbs = val / 8.0
    if force_mb:
        return f"{kbs / 1024.0:.2f} MB/s"
    if kbs >= 1024.0:
        return f"{kbs / 1024.0:.1f} MB/s"
    return f"{int(round(kbs))} KB/s"


def _parse_temp_c(raw_value):
    m = _TEMP_VAL_RE.search(str(raw_value))
    if not m:
        return None
    try:
        t = int(round(float(m.group(1).replace(",", "."))))
        if 20 <= t <= 125:
            return t
    except Exception:
        pass
    return None


def _find_lhm_cpu_temp(node):
    """Recursively find CPU temperature under CPU/Ryzen branch with strict priority."""
    candidates = []

    def _walk(n, in_cpu_branch=False):
        if isinstance(n, dict):
            text = str(n.get("Text", ""))
            text_low = text.lower()
            now_cpu = in_cpu_branch or ("ryzen" in text_low) or ("cpu" in text_low and "gpu" not in text_low)
            value = str(n.get("Value", ""))
            if now_cpu and "°c" in value.lower():
                t = _parse_temp_c(value)
                if t is not None:
                    if "core (tctl/tdie)" in text_low or "tctl/tdie" in text_low or "tdie" in text_low:
                        candidates.append((1, t))
                    elif "cpu package" in text_low or "package" in text_low:
                        candidates.append((2, t))
                    else:
                        candidates.append((3, t))
            for child in n.get("Children", []) or []:
                _walk(child, now_cpu)
        elif isinstance(n, list):
            for item in n:
                _walk(item, in_cpu_branch)

    _walk(node, False)
    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0])
    return candidates[0][1]

# Optional WMI reader for LibreHardwareMonitor / OpenHardwareMonitor (no install forced)
try:
    import wmi as _wmi
    _HAS_WMI = True
except Exception:
    _wmi = None
    _HAS_WMI = False


class StatsCollector:
    """Single daemon thread Smart-Idle collector backed by an in-memory cache."""

    def __init__(
        self,
        poll_interval=2.5,
        idle_timeout=15.0,
        gpu_interval=4.5,
        ping_interval=4.5,
        enable_gpu_poll=False,
    ):
        self._poll_interval = max(1.0, float(poll_interval))
        self._idle_timeout = max(5.0, float(idle_timeout))
        self._gpu_interval = max(3.0, float(gpu_interval))
        self._ping_interval = max(3.0, float(ping_interval))
        self._enable_gpu_poll = bool(enable_gpu_poll)

        self._lock = threading.Lock()
        self._wake_event = threading.Event()
        self._stop_event = threading.Event()
        self._thread = None

        self._last_request_time = time.monotonic()
        self._game_mode = False
        self._is_sleeping = False

        # NVML is lazy-imported only when enable_gpu_poll=True
        self._pynvml = None
        self._nvml_checked = False
        self._nvml_handle = None
        self._nvml_failed = False
        self._next_gpu_time = 0.0
        self._next_ping_time = 0.0
        self._next_cpu_temp_time = 0.0

        self._gpu_state = (None, None, None)
        self._cpu_temp = None
        self._ping_ms = None
        self._ping_fail_streak = 0
        self._pdh_thermal = _PdhThermalReader()
        self._icmp_pinger = _IcmpPinger(PING_TARGET)

        vm = psutil.virtual_memory()
        ram_total_gb = int(round(vm.total / (1024.0 ** 3)))

        self._cache = {
            "cpu_percent": 0.0,
            "cpu_temp": None,
            "gpu_percent": None,
            "gpu_temp": None,
            "gpu_power": None,
            "ram_used_gb": round(vm.used / (1024.0 ** 3), 1),
            "ram_total_gb": ram_total_gb,
            "ram_percent": round(vm.percent, 1),
            "net_down_kbps": 0.0,
            "net_up_kbps": 0.0,
            "net_down_str": _format_net_rate(0.0),
            "net_up_str": _format_net_rate(0.0),
            "ping_ms": None,
            "battery": None,
        }

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._last_request_time = time.monotonic()
        self._wake_event.set()
        self._thread = threading.Thread(target=self._run, name="bbbox-stats", daemon=True)
        self._thread.start()

    def stop(self, timeout=2.0):
        self._stop_event.set()
        self._wake_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout)
        if self._pynvml is not None and self._nvml_handle is not None:
            try:
                self._pynvml.nvmlShutdown()
            except Exception:
                pass
            self._nvml_handle = None
        self._pdh_thermal.close()
        self._icmp_pinger.close()

    def set_game_mode(self, enabled):
        enabled = bool(enabled)
        should_wake = False
        with self._lock:
            changed = (self._game_mode != enabled)
            self._game_mode = enabled
            if changed and not enabled:
                self._last_request_time = time.monotonic()
                should_wake = True
        if should_wake:
            self._wake_event.set()

    def get_stats(self):
        """Return cached snapshot immediately (<1ms) and wake collector if idle & GAME OFF."""
        now = time.monotonic()
        should_wake = False
        with self._lock:
            if not self._game_mode:
                self._last_request_time = now
                if self._is_sleeping:
                    should_wake = True
            snapshot = dict(self._cache)
        if should_wake:
            self._wake_event.set()
        return snapshot

    def is_sleeping(self):
        with self._lock:
            return self._is_sleeping

    def _read_cpu_temp(self, now):
        if now < self._next_cpu_temp_time:
            return self._cpu_temp

        temp_val = None

        # 1. Optional Priority 1: LibreHardwareMonitor HTTP (lazy-import urllib only when enabled)
        if ENABLE_LHM_HTTP:
            global _LOCAL_OPENER
            try:
                if _LOCAL_OPENER is None:
                    import urllib.request
                    _LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with _LOCAL_OPENER.open(LHM_HTTP_URL, timeout=0.3) as resp:
                    if resp.status == 200:
                        data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                        temp_val = _find_lhm_cpu_temp(data)
            except Exception:
                temp_val = None

        # 2. Optional Priority 2: WMI root\LibreHardwareMonitor / root\OpenHardwareMonitor (if wmi installed)
        if temp_val is None and _HAS_WMI:
            for ns in (r"root\LibreHardwareMonitor", r"root\OpenHardwareMonitor"):
                try:
                    client = _wmi.WMI(namespace=ns)
                    for sensor in client.Sensor():
                        if sensor.SensorType == "Temperature" and "cpu" in str(sensor.Name).lower():
                            temp_val = int(round(float(sensor.Value)))
                            break
                    if temp_val is not None:
                        break
                except Exception:
                    continue

        # 3. In-process Windows PDH Thermal Zone reader (zero subprocess, ~0.1ms)
        if temp_val is None:
            temp_val = self._pdh_thermal.read()

        self._cpu_temp = temp_val
        self._next_cpu_temp_time = now + (4.0 if temp_val is not None else 10.0)
        return temp_val

    def _read_gpu(self, now):
        if not self._enable_gpu_poll:
            return (None, None, None)

        if now < self._next_gpu_time:
            return self._gpu_state

        # Lazy-import pynvml once only when enable_gpu_poll is enabled
        if not self._nvml_checked:
            self._nvml_checked = True
            try:
                import pynvml as _pynvml
                self._pynvml = _pynvml
            except Exception:
                self._pynvml = None

        # Prefer in-process pynvml (0 subprocess)
        if self._pynvml is not None and not self._nvml_failed:
            try:
                if self._nvml_handle is None:
                    self._pynvml.nvmlInit()
                    self._nvml_handle = self._pynvml.nvmlDeviceGetHandleByIndex(0)
                util = self._pynvml.nvmlDeviceGetUtilizationRates(self._nvml_handle)
                temp = self._pynvml.nvmlDeviceGetTemperature(
                    self._nvml_handle, self._pynvml.NVML_TEMPERATURE_GPU
                )
                power_mw = self._pynvml.nvmlDeviceGetPowerUsage(self._nvml_handle)
                self._gpu_state = (int(util.gpu), int(temp), int(round(power_mw / 1000.0)))
                self._next_gpu_time = now + self._gpu_interval
                return self._gpu_state
            except Exception:
                self._nvml_failed = True
                self._gpu_state = (None, None, None)
                self._next_gpu_time = now + 30.0
                return self._gpu_state

        # Fallback: silent nvidia-smi (never wakes sleeping dGPU aggressively: 30s backoff on failure)
        if os.name != "nt":
            self._gpu_state = (None, None, None)
            self._next_gpu_time = now + 30.0
            return self._gpu_state

        try:
            res = subprocess.run(
                [
                    "nvidia-smi",
                    "--query-gpu=utilization.gpu,temperature.gpu,power.draw",
                    "--format=csv,noheader,nounits",
                ],
                shell=False,
                capture_output=True,
                text=True,
                timeout=2,
                creationflags=_CREATE_NO_WINDOW,
            )
            if res.returncode == 0 and res.stdout.strip():
                parts = [p.strip() for p in res.stdout.strip().splitlines()[0].split(",")]
                if len(parts) >= 3:
                    def _num(s):
                        try:
                            return int(round(float(s)))
                        except Exception:
                            return None
                    self._gpu_state = (_num(parts[0]), _num(parts[1]), _num(parts[2]))
                    self._next_gpu_time = now + self._gpu_interval
                    return self._gpu_state
        except Exception:
            pass

        self._gpu_state = (None, None, None)
        self._next_gpu_time = now + 30.0
        return self._gpu_state

    def _read_ping(self, now):
        if now < self._next_ping_time:
            return self._ping_ms
        self._next_ping_time = now + self._ping_interval

        rtt = self._icmp_pinger.ping_ms(timeout_ms=1000)
        if rtt is not None:
            self._ping_ms = rtt
            self._ping_fail_streak = 0
            return self._ping_ms

        self._ping_fail_streak += 1
        if self._ping_fail_streak >= 2:
            self._ping_ms = None
        return self._ping_ms

    def _collect_once(self, prev_net, prev_time):
        now_mono = time.monotonic()
        dt = max(now_mono - prev_time, 0.001)

        cpu_percent = round(psutil.cpu_percent(interval=None), 1)
        vm = psutil.virtual_memory()
        ram_used_gb = round(vm.used / (1024.0 ** 3), 1)
        ram_total_gb = int(round(vm.total / (1024.0 ** 3)))

        curr_net = psutil.net_io_counters()
        if curr_net is not None and prev_net is not None:
            bytes_sent = max(0, curr_net.bytes_sent - prev_net.bytes_sent)
            bytes_recv = max(0, curr_net.bytes_recv - prev_net.bytes_recv)
            net_up_kbps = round((bytes_sent * 8.0) / 1000.0 / dt, 1)
            net_down_kbps = round((bytes_recv * 8.0) / 1000.0 / dt, 1)
        else:
            net_up_kbps = 0.0
            net_down_kbps = 0.0

        battery = None
        try:
            batt = psutil.sensors_battery()
            if batt is not None:
                battery = {
                    "percent": int(round(batt.percent)),
                    "plugged": bool(batt.power_plugged),
                }
        except Exception:
            battery = None

        cpu_temp = self._read_cpu_temp(now_mono)
        gpu_percent, gpu_temp, gpu_power = self._read_gpu(now_mono)
        ping_ms = self._read_ping(now_mono)

        data = {
            "cpu_percent": cpu_percent,
            "cpu_temp": cpu_temp,
            "gpu_percent": gpu_percent,
            "gpu_temp": gpu_temp,
            "gpu_power": gpu_power,
            "ram_used_gb": ram_used_gb,
            "ram_total_gb": ram_total_gb,
            "ram_percent": round(vm.percent, 1),
            "net_down_kbps": net_down_kbps,
            "net_up_kbps": net_up_kbps,
            "net_down_str": _format_net_rate(net_down_kbps),
            "net_up_str": _format_net_rate(net_up_kbps),
            "ping_ms": ping_ms,
            "battery": battery,
        }
        return data, curr_net, now_mono

    def _run(self):
        psutil.cpu_percent(interval=None)
        prev_net = psutil.net_io_counters()
        prev_time = time.monotonic()

        try:
            initial, prev_net, prev_time = self._collect_once(prev_net, prev_time)
            with self._lock:
                self._cache = initial
        except Exception:
            pass

        while not self._stop_event.is_set():
            with self._lock:
                idle_for = time.monotonic() - self._last_request_time
                game_mode = self._game_mode

            if game_mode or idle_for >= self._idle_timeout:
                with self._lock:
                    self._is_sleeping = True
                self._wake_event.clear()
                self._wake_event.wait()
                if self._stop_event.is_set():
                    break
                with self._lock:
                    self._is_sleeping = False
                psutil.cpu_percent(interval=None)
                prev_net = psutil.net_io_counters()
                prev_time = time.monotonic()

            if self._stop_event.wait(self._poll_interval):
                break

            with self._lock:
                if self._game_mode:
                    continue

            try:
                data, prev_net, prev_time = self._collect_once(prev_net, prev_time)
                with self._lock:
                    self._cache = data
            except Exception:
                pass
