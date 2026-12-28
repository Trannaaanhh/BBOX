import ctypes
import json
import logging
import os
import signal
import socket
import sys
import threading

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

from flask import Flask, jsonify, render_template, request, send_from_directory
from werkzeug.serving import WSGIRequestHandler


class _FastRequestHandler(WSGIRequestHandler):
    """Enable HTTP/1.1 Keep-Alive and disable Nagle's algorithm for low LAN latency."""

    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

from core.actions import ActionRunner, _is_admin
from core.stats import StatsCollector

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")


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


config = load_config()
IS_ADMIN = _is_admin()

stats_collector = StatsCollector(
    poll_interval=config.get("poll_interval_sec", 2.5),
    idle_timeout=config.get("idle_timeout_sec", 15),
)
action_runner = ActionRunner(config.get("actions", []))

_game_mode_lock = threading.Lock()
_game_mode = bool(config.get("game_mode_default", False))
stats_collector.set_game_mode(_game_mode)

app = Flask(__name__)
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 31536000
app.json.sort_keys = False
app.json.compact = True

# Quiet Werkzeug request logging in production to cut I/O & speed up POST /api/action
logging.getLogger("werkzeug").setLevel(logging.ERROR)

stats_collector.start()


@app.after_request
def add_cache_headers(response):
    if request.path.startswith("/static/"):
        if request.args.get("v"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["Cache-Control"] = "public, max-age=31536000"
    elif request.path == "/favicon.ico":
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif request.path == "/" or request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response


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

        if "game_mode" in payload:
            if not isinstance(payload["game_mode"], bool):
                return jsonify({"ok": False, "error": "Invalid game_mode."}), 400
            effective_game_mode = payload["game_mode"]
        else:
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
    print(f"BlackBerry Box running: http://{lan_ip}:{port} | ADMIN: {'YES' if IS_ADMIN else 'NO'}", flush=True)
    try:
        app.run(
            host=host,
            port=port,
            threaded=True,
            debug=False,
            use_reloader=False,
            request_handler=_FastRequestHandler,
        )
    finally:
        stats_collector.stop(timeout=1.5)
