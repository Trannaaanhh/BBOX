import ctypes
import hashlib
import hmac
import json
import os
import secrets
import signal
import socket
import sys
import threading
import time

# Safe stdout/stderr for pythonw.exe (no console window)
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")

# Lower process priority so server never steals CPU from games
if os.name == "nt":
    try:
        _BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
        ctypes.windll.kernel32.SetPriorityClass(
            ctypes.windll.kernel32.GetCurrentProcess(),
            _BELOW_NORMAL_PRIORITY_CLASS,
        )
    except Exception:
        pass

from flask import Flask, jsonify, make_response, redirect, render_template, request, send_from_directory
from waitress import serve


from core.actions import ActionRunner, _is_admin
from core.stats import StatsCollector

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")

_AUTH_COOKIE_NAME = "bbbox_auth"
_AUTH_SECRET = secrets.token_hex(32)
_LOGIN_WINDOW_SEC = 60.0
_LOGIN_MAX_FAILS = 5

_LOGIN_HTML = """<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>BlackBerry Box</title>
  <style>
    * { box-sizing: border-box; -webkit-box-sizing: border-box; }
    html, body { margin: 0; padding: 0; height: 100%; background: #050506; color: #F4F4F5; font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; }
    .wrap { display: table; width: 100%; height: 100%; }
    .cell { display: table-cell; vertical-align: middle; text-align: center; padding: 16px; }
    .box { display: inline-block; width: 260px; max-width: 100%; background: #0D0E11; border: 1px solid #1F2024; border-radius: 4px; padding: 18px 16px; }
    .title { font-size: 12px; font-weight: bold; letter-spacing: 0.12em; color: #E5E7EB; margin-bottom: 12px; }
    .err { font-size: 11px; color: #EF4444; margin-bottom: 10px; }
    input { width: 100%; height: 40px; background: #1F2024; border: 1px solid #3F4148; border-radius: 4px; color: #FFFFFF; font-family: Consolas, monospace; font-size: 18px; letter-spacing: 0.25em; text-align: center; margin-bottom: 10px; outline: none; }
    input:focus { border-color: #FF5500; }
    button { width: 100%; height: 40px; background: #FF5500; border: 1px solid #FF5500; border-radius: 4px; color: #050506; font-size: 12px; font-weight: bold; letter-spacing: 0.1em; cursor: pointer; }
  </style>
</head>
<body>
  <div class="wrap"><div class="cell"><form class="box" method="post" action="/login">
    <div class="title">BLACKBERRY BOX &middot; PIN</div>
    __ERROR__
    <input type="password" name="pin" inputmode="numeric" autocomplete="off" placeholder="PIN" autofocus>
    <button type="submit">UNLOCK</button>
  </form></div></div>
</body>
</html>"""


def load_config(path=CONFIG_PATH):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _get_lan_ip():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Does not transmit packets; resolves primary LAN interface IPv4
        sock.connect(("192.168.1.1", 80))
        return sock.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        sock.close()


def _make_auth_token(pin_value):
    return hmac.new(
        _AUTH_SECRET.encode("utf-8"),
        pin_value.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


config = load_config()
IS_ADMIN = _is_admin()
ENABLE_GPU_POLL = bool(config.get("enable_gpu_poll", False))
CONFIGURED_PIN = str(config.get("pin", "") or "").strip()
_AUTH_TOKEN = _make_auth_token(CONFIGURED_PIN) if CONFIGURED_PIN else ""

_login_lock = threading.Lock()
_login_failures = {}

stats_collector = StatsCollector(
    poll_interval=config.get("poll_interval_sec", 2.5),
    idle_timeout=config.get("idle_timeout_sec", 15),
    enable_gpu_poll=ENABLE_GPU_POLL,
)
action_runner = ActionRunner(config.get("actions", []))

_game_mode_lock = threading.Lock()
_game_mode = bool(config.get("game_mode_default", False))
stats_collector.set_game_mode(_game_mode)

app = Flask(__name__)
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 31536000
app.json.sort_keys = False
app.json.compact = True

stats_collector.start()


def _is_authenticated():
    if not CONFIGURED_PIN:
        return True
    cookie_token = request.cookies.get(_AUTH_COOKIE_NAME, "")
    if cookie_token and hmac.compare_digest(cookie_token, _AUTH_TOKEN):
        return True
    header_pin = request.headers.get("X-BBBOX-PIN", "")
    if header_pin and hmac.compare_digest(header_pin.strip(), CONFIGURED_PIN):
        return True
    return False


def _is_login_rate_limited(client_ip):
    now = time.monotonic()
    with _login_lock:
        recent = [t for t in _login_failures.get(client_ip, []) if now - t < _LOGIN_WINDOW_SEC]
        if recent:
            _login_failures[client_ip] = recent
        else:
            _login_failures.pop(client_ip, None)
        return len(recent) >= _LOGIN_MAX_FAILS


def _record_login_failure(client_ip):
    now = time.monotonic()
    with _login_lock:
        recent = [t for t in _login_failures.get(client_ip, []) if now - t < _LOGIN_WINDOW_SEC]
        recent.append(now)
        _login_failures[client_ip] = recent


def _clear_login_failures(client_ip):
    with _login_lock:
        _login_failures.pop(client_ip, None)


def _render_login(error_msg="", status_code=200):
    err_html = f'<div class="err">{error_msg}</div>' if error_msg else ""
    return make_response(_LOGIN_HTML.replace("__ERROR__", err_html), status_code)


@app.before_request
def enforce_optional_pin():
    if not CONFIGURED_PIN:
        return None
    path = request.path
    if path.startswith("/static/") or path in ("/favicon.ico", "/login"):
        return None
    if _is_authenticated():
        return None
    if path.startswith("/api/"):
        return jsonify({"ok": False, "error": "Unauthorized."}), 401
    return redirect("/login")


@app.after_request
def add_cache_headers(response):
    if request.path.startswith("/static/"):
        if request.args.get("v"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["Cache-Control"] = "public, max-age=31536000"
    elif request.path == "/favicon.ico":
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif request.path in ("/", "/login") or request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response


@app.route("/login", methods=["GET", "POST"])
def login():
    if not CONFIGURED_PIN or _is_authenticated():
        return redirect("/")
    if request.method == "GET":
        return _render_login()

    client_ip = request.remote_addr or "unknown"
    if _is_login_rate_limited(client_ip):
        return _render_login("Quá nhiều lần thử. Đợi 1 phút.", 429)

    submitted_pin = (request.form.get("pin") or "").strip()
    if submitted_pin and hmac.compare_digest(submitted_pin, CONFIGURED_PIN):
        _clear_login_failures(client_ip)
        resp = make_response(redirect("/"))
        # Plain HTTP LAN on BB10, so Secure cannot be enabled; keep HttpOnly + SameSite=Lax
        resp.set_cookie(
            _AUTH_COOKIE_NAME,
            _AUTH_TOKEN,
            max_age=30 * 86400,
            httponly=True,
            samesite="Lax",
        )
        return resp

    _record_login_failure(client_ip)
    return _render_login("PIN không đúng.", 401)


@app.route("/favicon.ico", methods=["GET"])
def favicon():
    return send_from_directory(BASE_DIR, "blackberry_white.ico", mimetype="image/x-icon")


@app.route("/", methods=["GET"])
def index():
    with _game_mode_lock:
        current_game_mode = _game_mode
    poll_interval_ms = int(float(config.get("poll_interval_sec", 2.5)) * 1000)
    return render_template(
        "index.html",
        actions=action_runner.list_public_actions(),
        active_mouse=action_runner.get_active_mouse(),
        output_label=action_runner.get_output_label(),
        game_mode=current_game_mode,
        poll_interval_ms=poll_interval_ms,
        is_admin=IS_ADMIN,
    )


@app.route("/api/stats", methods=["GET"])
def api_stats():
    stats = stats_collector.get_stats()
    with _game_mode_lock:
        stats["game_mode"] = _game_mode
    stats["active_mouse"] = action_runner.get_active_mouse()
    stats["is_admin"] = IS_ADMIN
    return jsonify(stats)


@app.route("/api/game_mode", methods=["POST"])
def api_game_mode():
    global _game_mode
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("enabled"), bool):
        return jsonify({"ok": False, "error": "Invalid body."}), 400
    enabled = payload["enabled"]
    with _game_mode_lock:
        _game_mode = enabled
    stats_collector.set_game_mode(enabled)
    return jsonify({"ok": True, "game_mode": enabled})


@app.route("/api/action", methods=["POST"])
def api_action():
    try:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"ok": False, "error": "Invalid JSON."}), 400

        action_id = payload.get("id")
        if not isinstance(action_id, str) or not action_id.strip():
            return jsonify({"ok": False, "error": "Invalid action id."}), 400

        # Game Mode is strictly server-authoritative: ignore any client-supplied game_mode field
        with _game_mode_lock:
            effective_game_mode = _game_mode

        _, status_code, result = action_runner.execute(
            action_id,
            game_mode=effective_game_mode,
        )
        return jsonify(result), status_code
    except Exception as exc:
        return jsonify({"ok": False, "error": str(exc)}), 500


def _handle_shutdown(signum, frame):
    stats_collector.stop(timeout=1.5)
    raise SystemExit(0)


if __name__ == "__main__":
    for _sig_name in ("SIGINT", "SIGTERM"):
        _sig = getattr(signal, _sig_name, None)
        if _sig is not None:
            try:
                signal.signal(_sig, _handle_shutdown)
            except Exception:
                pass

    host = config.get("host", "0.0.0.0")
    port = int(config.get("port", 5000))
    lan_ip = _get_lan_ip()
    print(
        f"BlackBerry Box running: http://{lan_ip}:{port}"
        f" | ADMIN: {'YES' if IS_ADMIN else 'NO'}"
        f" | GPU: {'ON' if ENABLE_GPU_POLL else 'OFF'}"
        f" | PIN: {'ON' if CONFIGURED_PIN else 'OFF'}",
        flush=True,
    )
    try:
        serve(app, host=host, port=port, threads=4)
    finally:
        stats_collector.stop(timeout=1.5)
