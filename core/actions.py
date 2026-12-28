import ctypes
import json
import os
import subprocess
import threading
import time

# Verified USB Mouse Device Instance Paths (raw strings required — never touch laptop touchpad)
MOUSE_ATK_R1_ID = r"HID\VID_1D57&PID_FA60&MI_01\8&14a07f88&0&0000"
MOUSE_M348_ID = r"HID\VID_32C2&PID_0066&MI_01&Col01\8&29b4e88&0&0000"

MOUSE_MAP = {
    "atk_r1": {"id": MOUSE_ATK_R1_ID, "label": "ATK R1"},
    "m348": {"id": MOUSE_M348_ID, "label": "M348"},
}

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOUSE_STATE_PATH = os.path.join(BASE_DIR, "data", "mouse_state.json")
AUDIO_STATE_PATH = os.path.join(BASE_DIR, "data", "audio_state.json")

# Windows API constants
_KEYEVENTF_EXTENDEDKEY = 0x0001
_KEYEVENTF_KEYUP = 0x0002
_CREATE_NO_WINDOW = 0x08000000
_KEY_DELAY_SEC = 0.005

# Virtual-Key codes (extended flag marked where Windows requires it)
_VK_MAP = {
    "playpause": (0xB3, True),
    "nexttrack": (0xB0, True),
    "prevtrack": (0xB1, True),
    "stop": (0xB2, True),
    "volumemute": (0xAD, True),
    "volumedown": (0xAE, True),
    "volumeup": (0xAF, True),
    "win": (0x5B, True),
    "lwin": (0x5B, True),
    "rwin": (0x5C, True),
    "ctrl": (0x11, False),
    "control": (0x11, False),
    "shift": (0x10, False),
    "alt": (0x12, False),
    "esc": (0x1B, False),
    "escape": (0x1B, False),
    "tab": (0x09, False),
    "enter": (0x0D, False),
    "space": (0x20, False),
}

for _i in range(1, 13):
    _VK_MAP[f"f{_i}"] = (0x6F + _i, False)

for _c in "abcdefghijklmnopqrstuvwxyz":
    _VK_MAP[_c] = (ord(_c.upper()), False)

for _d in "0123456789":
    _VK_MAP[_d] = (ord(_d), False)


def _keybd_event(vk_code, is_extended, is_up):
    flags = 0
    if is_extended:
        flags |= _KEYEVENTF_EXTENDEDKEY
    if is_up:
        flags |= _KEYEVENTF_KEYUP
    ctypes.windll.user32.keybd_event(vk_code, 0, flags, 0)


def _resolve_vk(key_name):
    key = key_name.strip().lower()
    if key not in _VK_MAP:
        raise ValueError(f"Unsupported key: {key_name}")
    return _VK_MAP[key]


def _press_media_key(key_name):
    if os.name != "nt":
        raise RuntimeError("Media keys require Windows.")
    vk, ext = _resolve_vk(key_name)
    _keybd_event(vk, ext, False)
    _keybd_event(vk, ext, True)


def _send_hotkey(keys):
    if os.name != "nt":
        raise RuntimeError("Hotkeys require Windows.")
    resolved = [_resolve_vk(k) for k in keys]
    pressed = []
    try:
        for vk, ext in resolved:
            _keybd_event(vk, ext, False)
            pressed.append((vk, ext))
            time.sleep(_KEY_DELAY_SEC)
    finally:
        for vk, ext in reversed(pressed):
            _keybd_event(vk, ext, True)
            time.sleep(_KEY_DELAY_SEC)


def _run_system_command(command_name):
    cmd = command_name.strip().lower()
    if cmd == "lock":
        if os.name != "nt":
            raise RuntimeError("Lock command is only supported on Windows.")
        ctypes.windll.user32.LockWorkStation()
        return
    raise ValueError(f"Unsupported system command: {command_name}")


def _default_pnputil_runner(args):
    return subprocess.run(
        args,
        shell=False,
        capture_output=True,
        text=True,
        timeout=8,
        creationflags=_CREATE_NO_WINDOW if os.name == "nt" else 0,
    )


def _is_admin():
    if os.name != "nt":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _is_speakers_name(name):
    low = (name or "").strip().lower()
    return low.startswith("speakers") or ("speaker" in low) or low.startswith("loa")


def _short_output_label(name):
    raw = (name or "").strip()
    if not raw:
        return "OUTPUT"
    low = raw.lower()
    if "speaker" in low or low.startswith("loa"):
        return "SPEAKERS"
    if "headphone" in low:
        return "HEADPHONES"
    if "headset" in low:
        return "HEADSET"
    short = raw.split("(")[0].strip() or raw
    return short[:14].upper()


def _default_audio_list_and_set(target_id=None):
    """COM-safe helper using Pycaw. When target_id is None, returns (default_dev, active_devs)."""
    import comtypes
    from pycaw.constants import EDataFlow, ERole
    from pycaw.pycaw import AudioUtilities

    comtypes.CoInitialize()
    try:
        if target_id is not None:
            AudioUtilities.SetDefaultDevice(
                target_id,
                roles=[ERole.eConsole, ERole.eMultimedia, ERole.eCommunications],
            )
            return None
        default_dev = AudioUtilities.GetSpeakers()
        active_devs = AudioUtilities.GetAllDevices(
            data_flow=EDataFlow.eRender.value,
            device_state=1,
        )
        return default_dev, active_devs
    finally:
        comtypes.CoUninitialize()


def _atomic_write_json(path, payload):
    parent = os.path.dirname(path)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"))
        f.flush()
    os.replace(tmp_path, path)


class ActionRunner:
    """Executes only Allowlisted action IDs using Windows ctypes API, PowerShell PnpDevice, and Pycaw."""

    def __init__(
        self,
        actions_config,
        mouse_state_path=MOUSE_STATE_PATH,
        audio_state_path=AUDIO_STATE_PATH,
        pnputil_runner=None,
        admin_checker=None,
        audio_backend=None,
    ):
        self._actions = {}
        self._grid_actions = []
        self._mode_lock = threading.Lock()
        self._mode_indices = {}
        self._mouse_lock = threading.Lock()
        self._audio_lock = threading.Lock()
        self._mouse_state_path = mouse_state_path
        self._audio_state_path = audio_state_path
        self._is_custom_runner = pnputil_runner is not None
        self._ps_runner = pnputil_runner or _default_pnputil_runner
        self._admin_checker = admin_checker or _is_admin
        self._audio_backend = audio_backend or _default_audio_list_and_set
        self._active_mouse = self._load_mouse_state()
        self._audio_state = self._load_audio_state()

        for item in actions_config:
            action_id = item.get("id")
            if isinstance(action_id, str) and action_id.strip():
                entry = dict(item)
                self._actions[action_id] = entry
                if entry.get("placement", "grid") == "grid":
                    self._grid_actions.append(entry)
                cycle_modes = entry.get("cycle_modes")
                if isinstance(cycle_modes, list) and cycle_modes:
                    self._mode_indices[action_id] = 0

        # Always ensure switch_mouse & switch_output are allowlisted (safe_in_game=True)
        if "switch_mouse" not in self._actions:
            self._actions["switch_mouse"] = {
                "id": "switch_mouse",
                "label": "Switch Mouse",
                "type": "switch_mouse",
                "safe_in_game": True,
                "placement": "side",
            }
        if "switch_output" not in self._actions:
            self._actions["switch_output"] = {
                "id": "switch_output",
                "label": "Output",
                "type": "switch_output",
                "safe_in_game": True,
                "placement": "side",
            }

    def _load_mouse_state(self):
        try:
            with open(self._mouse_state_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            key = data.get("active_mouse")
            if key in MOUSE_MAP:
                return key
        except Exception:
            pass
        return "atk_r1"

    def _save_mouse_state(self, key):
        try:
            _atomic_write_json(self._mouse_state_path, {"active_mouse": key})
        except Exception:
            pass

    def _load_audio_state(self):
        default_state = {
            "speakers_id": "",
            "speakers_name": "",
            "other_id": "",
            "other_name": "",
            "last_label": "OUTPUT",
        }
        try:
            with open(self._audio_state_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                for k in default_state:
                    if isinstance(data.get(k), str):
                        default_state[k] = data[k]
        except Exception:
            pass
        return default_state

    def _save_audio_state(self, state):
        try:
            _atomic_write_json(self._audio_state_path, state)
        except Exception:
            pass

    def get_active_mouse(self):
        with self._mouse_lock:
            return self._active_mouse

    def get_output_label(self):
        with self._audio_lock:
            return self._audio_state.get("last_label") or "OUTPUT"

    def list_public_actions(self):
        result = []
        for item in self._grid_actions:
            entry = {
                "id": item["id"],
                "label": item.get("label", item["id"]),
                "safe_in_game": bool(item.get("safe_in_game", False)),
            }
            cycle_modes = item.get("cycle_modes")
            if isinstance(cycle_modes, list) and cycle_modes:
                with self._mode_lock:
                    idx = self._mode_indices.get(item["id"], 0) % len(cycle_modes)
                entry["current_mode"] = str(cycle_modes[idx])
            result.append(entry)
        return result

    def _switch_mouse(self):
        with self._mouse_lock:
            old_key = self._active_mouse
            target_key = "m348" if old_key == "atk_r1" else "atk_r1"
            old_id = MOUSE_MAP[old_key]["id"]
            target_id = MOUSE_MAP[target_key]["id"]

            # Fail fast before spawning PowerShell when not running elevated
            if not self._is_custom_runner and not self._admin_checker():
                return False, 500, {
                    "ok": False,
                    "id": "switch_mouse",
                    "active_mouse": old_key,
                    "error": "Cần quyền Administrator để đổi chuột.",
                }

            # Safety order: ENABLE target FIRST via PowerShell PnpDevice, only DISABLE old if enable succeeds
            enable_cmd = [
                "powershell",
                "-NoProfile",
                "-WindowStyle",
                "Hidden",
                "-Command",
                f"Enable-PnpDevice -InstanceId '{target_id}' -Confirm:$false -ErrorAction Stop",
            ]
            disable_cmd = [
                "powershell",
                "-NoProfile",
                "-WindowStyle",
                "Hidden",
                "-Command",
                f"Disable-PnpDevice -InstanceId '{old_id}' -Confirm:$false -ErrorAction Stop",
            ]

            try:
                res_enable = self._ps_runner(enable_cmd)
            except Exception as exc:
                return False, 500, {
                    "ok": False,
                    "id": "switch_mouse",
                    "active_mouse": old_key,
                    "error": f"Enable failed: {exc}",
                }

            if res_enable.returncode != 0:
                hint = "Cần quyền Admin" if not self._admin_checker() else "Enable-PnpDevice lỗi"
                detail = (getattr(res_enable, "stderr", "") or getattr(res_enable, "stdout", "") or "").strip()
                err = hint if not detail else f"{hint}: {detail[:80]}"
                return False, 500, {
                    "ok": False,
                    "id": "switch_mouse",
                    "active_mouse": old_key,
                    "error": err,
                }

            try:
                res_disable = self._ps_runner(disable_cmd)
            except Exception as exc:
                return False, 500, {
                    "ok": False,
                    "id": "switch_mouse",
                    "active_mouse": old_key,
                    "error": f"Disable failed: {exc}",
                }

            if res_disable.returncode != 0:
                hint = "Cần quyền Admin" if not self._admin_checker() else "Disable-PnpDevice lỗi"
                detail = (getattr(res_disable, "stderr", "") or getattr(res_disable, "stdout", "") or "").strip()
                err = hint if not detail else f"{hint}: {detail[:80]}"
                return False, 500, {
                    "ok": False,
                    "id": "switch_mouse",
                    "active_mouse": old_key,
                    "error": err,
                }

            self._active_mouse = target_key
            self._save_mouse_state(target_key)

            target_label = MOUSE_MAP[target_key]["label"]
            return True, 200, {
                "ok": True,
                "id": "switch_mouse",
                "active_mouse": target_key,
                "label": target_label,
            }

    def _switch_output(self):
        with self._audio_lock:
            try:
                default_dev, active_devs = self._audio_backend(None)
            except Exception as exc:
                return False, 500, {
                    "ok": False,
                    "id": "switch_output",
                    "error": f"Audio error: {exc}",
                }

            active_by_id = {}
            for dev in (active_devs or []):
                dev_id = getattr(dev, "id", None)
                if dev_id:
                    active_by_id[dev_id] = dev

            curr_id = getattr(default_dev, "id", "") if default_dev is not None else ""
            curr_name = getattr(default_dev, "FriendlyName", "") if default_dev is not None else ""
            if not curr_id:
                return False, 500, {
                    "ok": False,
                    "id": "switch_output",
                    "error": "No default output.",
                }

            state = dict(self._audio_state)
            curr_is_speakers = _is_speakers_name(curr_name)

            # Remember current default device so choosing a new headset once via Win+Ctrl+V updates it
            if curr_is_speakers:
                state["speakers_id"] = curr_id
                state["speakers_name"] = curr_name
            else:
                state["other_id"] = curr_id
                state["other_name"] = curr_name

            target_id = ""
            target_name = ""

            if curr_is_speakers:
                remembered_id = state.get("other_id", "")
                if remembered_id:
                    if remembered_id not in active_by_id:
                        self._audio_state = state
                        self._save_audio_state(state)
                        return False, 409, {
                            "ok": False,
                            "id": "switch_output",
                            "output_label": _short_output_label(curr_name),
                            "error": "Output đã nhớ không kết nối.",
                        }
                    target_id = remembered_id
                    target_name = getattr(active_by_id[remembered_id], "FriendlyName", state.get("other_name", ""))
                else:
                    # First-time toggle: pick first active non-Speakers device if available
                    for dev_id, dev in active_by_id.items():
                        dname = getattr(dev, "FriendlyName", "")
                        if dev_id != curr_id and not _is_speakers_name(dname):
                            target_id = dev_id
                            target_name = dname
                            break
                    if not target_id:
                        return False, 409, {
                            "ok": False,
                            "id": "switch_output",
                            "output_label": _short_output_label(curr_name),
                            "error": "Chưa có output thứ 2.",
                        }
            else:
                remembered_spk = state.get("speakers_id", "")
                if remembered_spk and remembered_spk in active_by_id:
                    target_id = remembered_spk
                    target_name = getattr(active_by_id[remembered_spk], "FriendlyName", state.get("speakers_name", ""))
                else:
                    for dev_id, dev in active_by_id.items():
                        dname = getattr(dev, "FriendlyName", "")
                        if dev_id != curr_id and _is_speakers_name(dname):
                            target_id = dev_id
                            target_name = dname
                            break
                    if not target_id:
                        return False, 409, {
                            "ok": False,
                            "id": "switch_output",
                            "output_label": _short_output_label(curr_name),
                            "error": "Speakers không kết nối.",
                        }

            try:
                self._audio_backend(target_id)
            except Exception as exc:
                return False, 500, {
                    "ok": False,
                    "id": "switch_output",
                    "output_label": _short_output_label(curr_name),
                    "error": f"Switch failed: {exc}",
                }

            if _is_speakers_name(target_name):
                state["speakers_id"] = target_id
                state["speakers_name"] = target_name
            else:
                state["other_id"] = target_id
                state["other_name"] = target_name

            short_lbl = _short_output_label(target_name)
            state["last_label"] = short_lbl
            self._audio_state = state
            self._save_audio_state(state)

            return True, 200, {
                "ok": True,
                "id": "switch_output",
                "output_label": short_lbl,
                "output_name": target_name,
                "label": short_lbl,
            }

    def execute(self, action_id, game_mode=False):
        if not isinstance(action_id, str) or not action_id.strip():
            return False, 400, {"ok": False, "error": "Invalid action id."}

        action = self._actions.get(action_id)
        if action is None:
            return False, 403, {"ok": False, "error": "Not in allowlist."}

        if game_mode and not bool(action.get("safe_in_game", False)):
            return False, 403, {"ok": False, "id": action_id, "error": "Locked."}

        action_type = action.get("type", "").lower()
        if action_type == "switch_mouse":
            return self._switch_mouse()
        if action_type == "switch_output":
            return self._switch_output()

        try:
            if action_type == "media_key":
                _press_media_key(action["key"])
            elif action_type == "hotkey":
                raw_keys = action.get("keys", [])
                if not isinstance(raw_keys, list) or not raw_keys:
                    return False, 500, {"ok": False, "error": "Invalid hotkey."}
                keys = [str(k).strip().lower() for k in raw_keys if isinstance(k, str) and k.strip()]
                if not keys:
                    return False, 500, {"ok": False, "error": "Empty hotkey."}
                _send_hotkey(keys)
            elif action_type == "system":
                _run_system_command(action["command"])
            else:
                return False, 500, {"ok": False, "error": "Unknown action type."}
        except Exception as exc:
            return False, 500, {"ok": False, "id": action_id, "error": str(exc)}

        label = action.get("label", action_id)
        response = {"ok": True, "id": action_id, "label": label}

        cycle_modes = action.get("cycle_modes")
        if isinstance(cycle_modes, list) and cycle_modes:
            with self._mode_lock:
                next_idx = (self._mode_indices.get(action_id, 0) + 1) % len(cycle_modes)
                self._mode_indices[action_id] = next_idx
                current_mode = str(cycle_modes[next_idx])
            response["mode"] = current_mode
            response["label"] = f"Mode: {current_mode}"

        return True, 200, response
