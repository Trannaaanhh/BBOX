# Changelog — BlackBerry Box

> Lưu ý: Thư mục dự án không có `.git` repository; các mục dưới đây được tổng hợp trung thực từ trạng thái mã nguồn, cấu trúc file và bản backup (`static/deck_backup.gif`, `core/monitor.py`, tài liệu `docs/`) đang có trên đĩa.

## v3.1 — Tối ưu hệ thống & zero-subprocess telemetry
- **Mạng & Server (`server.py`):** Bật **`HTTP/1.1` Keep-Alive** + **`TCP_NODELAY`** (`disable_nagle_algorithm = True`) qua `_FastRequestHandler` để tái sử dụng kết nối TCP trên Wi-Fi LAN; thêm route **`GET /favicon.ico`** (trả `blackberry_white.ico` kèm cache `immutable`, hết lỗi `404`).
- **Telemetry 0 subprocess (`core/stats.py`, `requirements.txt`):**
  - Cài **`nvidia-ml-py`** (`pynvml`) để đọc GPU in-process thay cho subprocess `nvidia-smi.exe` (`82.68 ms`).
  - Thay subprocess `ping.exe` (`69.81 ms`) bằng Windows **`iphlpapi.dll` (`IcmpSendEcho` qua `ctypes`)** in-process, giữ nguyên timeout `1000ms` và logic 2 lần lỗi mới về `--ms`.
  - Lazy-import `urllib.request` chỉ khi `ENABLE_LHM_HTTP = True` để tiết kiệm RAM khởi động.
- **Dọn gọn `.venv` & repo:** Gỡ 10 gói thừa (`imageio-ffmpeg`, `pillow`, `PyAutoGUI`, `PyScreeze`, `MouseInfo`, `PyGetWindow`, `PyMsgBox`, `pyperclip`, `PyRect`, `pytweening` — tiết kiệm ~116 MB trên đĩa) và xóa 3 file cũ/trùng (`core/monitor.py`, bản `docs/` tên cũ, `deck.gif` gốc).

## v3.0 — `?v=19` (Nút chuyển OUTPUT & dock gọn hơn)
- **Audio Output Switcher (`core/actions.py`, `requirements.txt`):**
  - Thêm `pycaw` + `comtypes`; cài `switch_output` (`safe_in_game: true`) dùng `POST /api/action`, **không thêm polling hay background thread**.
  - Khởi tạo COM trong request (`CoInitialize` / `CoUninitialize`) dưới `_audio_lock`, đặt thiết bị mặc định cho cả 3 vai trò (`eConsole`, `eMultimedia`, `eCommunications`).
  - Tự ghi nhớ Speakers và output khác dùng gần nhất vào `data/audio_state.json` (atomic write, ignored trong Git). Thiết bị đã nhớ bị ngắt kết nối thì báo lỗi gọn (`409 DISCONNECTED`) và giữ nguyên output hiện tại.
- **Giao diện gọn hơn (`templates/index.html`, `static/style.css`, `static/app.js`, `config.json` — `?v=19`):**
  - Bỏ hoàn toàn Pomodoro (HTML, CSS, JS timer), thay chỗ bằng nút **OUTPUT**.
  - Đổi nhãn `Alt+Tab` → **SWITCH APP** và `Win+Shift+S` → **SCREENSHOT**.
  - Thêm 3 icon nét đơn sắc local từ Lucide (`static/icons/audio-lines.svg`, `panels-top-left.svg`, `crop.svg`), không emoji, không icon font, không CDN.
  - Cập nhật `README.md`, `CHANGELOG.md` và `.gitignore`.

## v2.x — `?v=18` (Audit sâu & hoàn thiện tài liệu)
- **Tối ưu nhiệt độ CPU in-process (PDH):** Loại bỏ hoàn toàn nhánh spawn `powershell.exe` định kỳ trong `core/stats.py`, chuyển sang đọc trực tiếp qua `pdh.dll` (`ctypes`, `\Thermal Zone Information(\_TZ.TZ01)\Temperature`, chu kỳ `4s`, tự `PdhCloseQuery` khi `stop()`). Thêm cờ `ENABLE_LHM_HTTP = False` để tránh timeout `0.3s` khi chưa bật LibreHardwareMonitor.
- **Backend (`server.py`, `core/actions.py`, `core/stats.py`):**
  - Thêm 1 dòng log khởi động ngắn duy nhất (`http://<IPv4>:5000 | ADMIN: YES/NO`), đăng ký signal handler `SIGINT`/`SIGTERM` để dừng `stats_collector` sạch.
  - Chuẩn hóa cache header: `Cache-Control: no-store, no-cache, must-revalidate, max-age=0` cho `/` và `/api/*`; `public, max-age=31536000, immutable` cho `/static/*?v=`.
  - Bật `app.json.sort_keys = False` & `app.json.compact = True`; siết kiểm tra kiểu `id` và `game_mode` (trả `400` gọn gàng cho payload sai).
  - Kiểm tra quyền Admin (`_admin_checker()`) **sớm trước khi spawn PowerShell** trong `_switch_mouse()` để báo `ERR: ADMIN` tức thì.
  - Ghi bền vững `data/mouse_state.json` bằng **atomic write** (`.tmp` + `os.replace`) dưới lock.
  - Bypass system proxy (`ProxyHandler({})`) khi gọi `http://127.0.0.1:8085/data.json`; tăng chu kỳ `PerfTZ` fallback từ `6s` → `8s`.
  - Giảm `_KEY_DELAY_SEC` từ `0.006s` → `0.005s`.
  - Tạo `start_admin.bat` tự nâng quyền Administrator *(đã gỡ ở bản dọn gọn sau đó vì dùng shortcut Admin trực tiếp)*.
  - Tinh gọn [requirements.txt](file:///d:/TheGioiLapTrinh/Blackberry%20Box/requirements.txt) về `flask`, `psutil` (bỏ `pyautogui` không còn dùng).
- **Frontend (`templates/index.html`, `static/app.js` — `?v=18`):**
  - Thêm `setStyle()` diff helper trong `fitLayout()` để chỉ ghi CSS inline khi giá trị thay đổi; cache `lastGameModeUI` trong `applyGameModeUI()`; xóa mảng chết `gridButtons`.
  - Hủy timer cũ trước khi lên lịch `orientTimer1`/`orientTimer2` trong `onOrientationChange()`.
  - Chuẩn hóa công thức chia chiều cao dọc cho `fitLayout()` để tăng đơn điệu theo chiều cao màn hình (`360×540`: `grid=296px, gif=64px`; `360×640`: `grid=346px, gif=114px`).
  - Dọn chú thích `ONLINE/OFFLINE` cũ còn sót trong `templates/index.html`.
- **Tài liệu:** Tạo mới `README.md` và `CHANGELOG.md`, thêm banner liên kết trong `docs/`.

## v2.x — `?v=17` (Mốc đã xác nhận OK trên BlackBerry Leap)
- Bỏ hẳn chữ `ONLINE`/`OFFLINE`, chỉ giữ 1 chấm tròn `#conn-dot` (`10px×10px`, `#FF5500` online / `#3E424A` offline) ở góc trên phải `.clock-box`.
- Tái cấu trúc `templates/index.html` thành 5 vùng (`#clock-box`, `#stats-box`, `#grid-box`, `#gif-stage`, `#side-dock`) với `body.is-landscape` / `body.is-portrait` và `fitLayout()` chạy 2 nhịp `orientationchange` (`150ms` + `450ms`) + `scrollTo(0, 0)`.

## v2.x — `?v=14` → `?v=16`
- **`?v=16`:** Căn giữa cụm giờ/ngày ở `.top-right`, ghim status tuyệt đối (không dùng `transform`).
- **`?v=15`:** Neo cứng `.side-dock` (`bottom: 0; padding-bottom: 6px;`) chống che nút `GAME OFF` khi xoay ngang; tăng cỡ chữ dải thông số và ngày tháng; chuẩn hóa tốc độ mạng `KB/s` / `MB/s` kèm cờ `NET_FORCE_MB`; ping timeout `1000ms` + giữ giá trị cũ khi rớt lẻ 1 gói; bổ sung đọc nhiệt độ CPU qua `http://127.0.0.1:8085/data.json`, WMI và fallback `Win32_PerfFormattedData_Counters_ThermalZoneInformation`.
- **`?v=14`:** Bỏ dòng `"BB BOX"`, gộp top-row thành 1 hàng ngang duy nhất, đổi nhãn 5 ô thông số về trắng `#E5E7EB`, nâng nút `SWITCH MOUSE` thành nút 2 dòng lớn, cắt viền rỗng `static/deck.gif` (`300×300` → `286×256`, `6 frames`, `40ms`, RGB nền `#050506`, `133.2 KB`, `opacity: 1`).

## v2 (Tái cấu trúc hiệu năng cốt lõi & đổi chuột)
- Loại bỏ `pyautogui`, chuyển toàn bộ phím media/system sang Windows `ctypes.windll.user32.keybd_event` + `LockWorkStation()`.
- Thay `core/monitor.py` bằng `core/stats.py` (1 daemon thread Smart-Idle, ngủ khi `game_mode=True` hoặc idle `15s`, hỗ trợ GPU `pynvml`/`nvidia-smi`, ping và CPU temp).
- Hạ ưu tiên tiến trình `BELOW_NORMAL_PRIORITY_CLASS`, tắt log `werkzeug` (`logging.ERROR`), an toàn `pythonw.exe` (`stdout`/`stderr` → `os.devnull`).
- Thêm `switch_mouse` (Attack Shark R1 ↔ M348 Pro) dùng PowerShell `Enable-PnpDevice` / `Disable-PnpDevice` (thay `pnputil` bị lỗi mã 50), nguyên tắc Enable trước → Disable sau.
- Tối ưu ES5 (`touchstart` + `e.preventDefault()`, chống gửi đúp, optimistic UI, `xhr.timeout` + `setTimeout` abort fallback).

## v1 (Bản nền ban đầu — tổng hợp từ `core/monitor.py`, `static/deck_backup.gif` và `docs/`)
- Kiến trúc Flask ban đầu dùng `core/monitor.py`, `pyautogui` và `requirements.txt` gồm `flask`, `psutil`, `pyautogui`.
- Lưới 3×3 (`Play/Pause`, `G-Helper Mode` thay `Next`, `Mute`, `Vol+`, `Vol-`, `Lock`, `Task Manager`, `Alt+Tab` thay `Win+D`, `Win+Shift+S`).
- Header cũ có chữ `"BB BOX"` và text `"ONLINE/OFFLINE"`, ảnh động gốc `static/deck_backup.gif` (`300×300`, RGBA, `171.93 KB`).
