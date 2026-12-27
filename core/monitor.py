import os
import threading
import time

import psutil


def _format_uptime(seconds):
    total_seconds = max(0, int(seconds))
    days, rem = divmod(total_seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, _ = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours}h {minutes}m"
    return f"{hours}h {minutes}m"


class SystemMonitor:
    """Single-thread Smart-Idle PC stats collector backed by an in-memory cache."""

    def __init__(self, poll_interval=2.0, idle_timeout=15.0, disk_path=None):
        self._poll_interval = max(0.5, float(poll_interval))
        self._idle_timeout = max(5.0, float(idle_timeout))
        self._disk_path = disk_path or self._default_disk_path()

        self._lock = threading.Lock()
        self._wake_event = threading.Event()
        self._stop_event = threading.Event()
        self._thread = None

        self._last_request_time = time.monotonic()
        self._is_sleeping = False
        self._boot_time = psutil.boot_time()

        self._cache = {
            "cpu": 0.0,
            "ram": 0.0,
            "disk": 0.0,
            "net_up_kbps": 0.0,
            "net_down_kbps": 0.0,
            "battery": None,
            "uptime": 0,
            "uptime_str": "0h 0m",
            "timestamp": time.time(),
        }

    @staticmethod
    def _default_disk_path():
        if os.name == "nt":
            drive = os.path.splitdrive(os.getcwd())[0]
            return f"{drive}\\" if drive else "C:\\"
        return "/"

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._last_request_time = time.monotonic()
        self._wake_event.set()
        self._thread = threading.Thread(target=self._run, name="bbbox-monitor", daemon=True)
        self._thread.start()

    def stop(self, timeout=2.0):
        self._stop_event.set()
        self._wake_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=timeout)

    def get_stats(self):
        """Return cached stats immediately (< 5 ms) and wake collector if idle."""
        now = time.monotonic()
        should_wake = False
        with self._lock:
            self._last_request_time = now
            snapshot = dict(self._cache)
            if self._is_sleeping:
                should_wake = True

        if should_wake:
            self._wake_event.set()

        return snapshot

    def is_sleeping(self):
        with self._lock:
            return self._is_sleeping

    def _collect_once(self, prev_net, prev_time):
        now_mono = time.monotonic()
        dt = max(now_mono - prev_time, 0.001)

        cpu = round(psutil.cpu_percent(interval=None), 1)
        ram = round(psutil.virtual_memory().percent, 1)
        disk = round(psutil.disk_usage(self._disk_path).percent, 1)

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
        batt = psutil.sensors_battery()
        if batt is not None:
            battery = {
                "percent": int(round(batt.percent)),
                "plugged": bool(batt.power_plugged),
            }

        uptime_sec = max(0, int(time.time() - self._boot_time))
        data = {
            "cpu": cpu,
            "ram": ram,
            "disk": disk,
            "net_up_kbps": net_up_kbps,
            "net_down_kbps": net_down_kbps,
            "battery": battery,
            "uptime": uptime_sec,
            "uptime_str": _format_uptime(uptime_sec),
            "timestamp": time.time(),
        }
        return data, curr_net, now_mono

    def _run(self):
        # Prime CPU and network baselines
        psutil.cpu_percent(interval=None)
        prev_net = psutil.net_io_counters()
        prev_time = time.monotonic()

        # Populate initial snapshot right away
        try:
            initial, prev_net, prev_time = self._collect_once(prev_net, prev_time)
            with self._lock:
                self._cache = initial
        except Exception:
            pass

        while not self._stop_event.is_set():
            with self._lock:
                idle_for = time.monotonic() - self._last_request_time

            if idle_for >= self._idle_timeout:
                with self._lock:
                    self._is_sleeping = True
                self._wake_event.clear()
                # Sleep with ~0% CPU until a client request or stop() wakes us
                self._wake_event.wait()
                if self._stop_event.is_set():
                    break
                with self._lock:
                    self._is_sleeping = False
                # Reset baselines after waking to avoid spike from sleep window
                psutil.cpu_percent(interval=None)
                prev_net = psutil.net_io_counters()
                prev_time = time.monotonic()

            if self._stop_event.wait(self._poll_interval):
                break

            try:
                data, prev_net, prev_time = self._collect_once(prev_net, prev_time)
                with self._lock:
                    self._cache = data
            except Exception:
                # Keep server alive even if a transient psutil read fails
                pass
