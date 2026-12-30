# Changelog — BlackBerry Box

> Lịch sử các mốc `v18`, `v20`, `v3.1` trở đi được theo dõi trực tiếp bằng Git tag trên repo. Các mốc cũ hơn (`v1` → `?v=17`) được tổng hợp từ mã nguồn và bản lưu cục bộ trước khi khởi tạo Git.

## v3.2 — Waitress HTTP/1.1, gộp PowerShell đổi chuột, GPU Eco Gating & Bảo vệ LAN
- **Waitress server (`server.py`, `requirements.txt`):** Thay `app.run()` và `_FastRequestHandler` bằng `waitress.serve(app, host=host, port=port, threads=4)` để giữ kết nối HTTP/1.1 Keep-Alive thực sự (và `TCP_NODELAY` mặc định).
- **Gộp `switch_mouse` thành 1 tiến trình PowerShell (`core/actions.py`):** Chạy `powershell -NoProfile -NonInteractive -WindowStyle Hidden`, bật thiết bị đích trước rồi mới tắt thiết bị cũ (exit code `10`/`11` nếu lỗi), chỉ lưu `data/mouse_state.json` khi cả hai lệnh thành công, timeout tổng `16s`.
- **GPU polling tôn trọng `enable_gpu_poll` (`core/stats.py`, `server.py`):**
  - Collector mặc định tắt GPU nếu không được truyền cấu hình; `config.json` hiện đặt `enable_gpu_poll: true`, nên bản này đang poll GPU. Khi đặt `false`, collector **bỏ qua cả `pynvml` (`nvml.dll`) lẫn `nvidia-smi`** và không import `pynvml`, giúp giữ dGPU ngủ.
  - Dòng khởi động server in kèm trạng thái `GPU: ON/OFF` và `PIN: ON/OFF`.
- **Bảo vệ mạng LAN (`server.py`):**
  - Kích hoạt xác thực **`pin` tùy chọn** đọc từ `config.json`: khi `pin` khác rỗng, bảo vệ `/` và toàn bộ `/api/*` bằng cookie `HttpOnly; SameSite=Lax` (ký HMAC với secret ngẫu nhiên theo tiến trình) hoặc header `X-BBBOX-PIN`, so sánh hằng thời gian bằng `hmac.compare_digest`.
  - Thêm trang `/login` đơn giản (ES5/CSS an toàn cho BB10) kèm giới hạn thử sai (`5` lần / `60s` mỗi IP → `429`).
  - **Game Mode do server quyết định:** `POST /api/action` luôn đọc trạng thái `_game_mode` của server và **bỏ qua** trường `game_mode` do client gửi lên, không còn bypass được khóa Game Mode bằng request giả.
- **Tài liệu (`CHANGELOG.md`, `docs/plan.md`, `README.md`):**
  - Sửa lại ghi chú Git và trạng thái các file đã xóa ở `v3.1` (`core/monitor.py`, `deck.gif` gốc, bản `docs/` tên cũ).
  - Đồng bộ mô tả `enable_gpu_poll`, `pin`, và Game Mode trong `docs/plan.md` và `README.md`.
- Giữ nguyên giao diện và bộ 18 icon SVG (`?v=20`).

## v3.1 — Tối ưu hệ thống & zero-subprocess telemetry *(tag `v3.1`, commit `b0ec049`)*
- **Mạng & Server (`server.py`):** Mốc này dùng Werkzeug dev server; thêm route **`GET /favicon.ico`** (trả `blackberry_white.ico` kèm cache `immutable`, hết lỗi `404`). Waitress thay Werkzeug từ `v3.2` để giữ kết nối HTTP/1.1 thật sự.
- **Telemetry 0 subprocess (`core/stats.py`, `requirements.txt`):**
  - Cài **`nvidia-ml-py`** (`pynvml`) để đọc GPU in-process thay cho subprocess `nvidia-smi.exe` (`82.68 ms`).
  - Thay subprocess `ping.exe` (`69.81 ms`) bằng Windows **`iphlpapi.dll` (`IcmpSendEcho` qua `ctypes`)** in-process, giữ nguyên timeout `1000ms` và logic 2 lần lỗi mới về `--ms`.
  - Lazy-import `urllib.request` chỉ khi `ENABLE_LHM_HTTP = True` để tiết kiệm RAM khởi động.
- **Dọn gọn `.venv` & repo:** Gỡ 10 gói thừa (`imageio-ffmpeg`, `pillow`, `PyAutoGUI`, `PyScreeze`, `MouseInfo`, `PyGetWindow`, `PyMsgBox`, `pyperclip`, `PyRect`, `pytweening` — tiết kiệm ~116 MB trên đĩa) và **đã xóa 3 file cũ/trùng khỏi repo & ổ đĩa** (`core/monitor.py`, `docs/blackberry_box_t_i_li_u_k_ho_ch_k_thu_t_tri_n_khai.md`, `deck.gif` ở thư mục gốc). Giữ `static/deck_backup.gif` và `static/viabrowser.apk` cục bộ (ignored trong Git).

## v3.0 — `?v=20` (Nút chuyển OUTPUT, dock gọn & 18 icon Lucide) *(tag `v20`, commit `fd0d6d1`)*
- **Audio Output Switcher (`core/actions.py`, `requirements.txt`):**
  - Thêm `pycaw` + `comtypes`; cài `switch_output` (`safe_in_game: true`) dùng `POST /api/action`, **không thêm polling hay background thread**.
  - Khởi tạo COM trong request (`CoInitialize` / `CoUninitialize`) dưới `_audio_lock`, đặt thiết bị mặc định cho cả 3 vai trò (`eConsole`, `eMultimedia`, `eCommunications`).
  - Tự ghi nhớ Speakers và output khác dùng gần nhất vào `data/audio_state.json` (atomic write, ignored trong Git). Thiết bị đã nhớ bị ngắt kết nối thì báo lỗi gọn (`409 DISCONNECTED`) và giữ nguyên output hiện tại.
- **Giao diện gọn hơn (`templates/index.html`, `static/style.css`, `static/app.js`, `config.json` — `?v=19` → `?v=20`):**
  - Bỏ hoàn toàn Pomodoro (HTML, CSS, JS timer), thay chỗ bằng nút **OUTPUT**.
  - Đổi nhãn `Alt+Tab` → **SWITCH APP** và `Win+Shift+S` → **SCREENSHOT**.
  - Đồng bộ nút `SWITCH MOUSE` cùng kiểu nền/viền với `OUTPUT` và `GAME OFF`.
  - Thêm **18 icon nét đơn sắc local từ Lucide** trong `static/icons/` (cho toàn bộ 9 nút lưới 3×3, `OUTPUT`, `SWITCH MOUSE`, 5 ô thông số và giờ/ngày), không emoji, không icon font, không CDN.
  - Cập nhật `README.md`, `CHANGELOG.md` và `.gitignore`.

## v2.x — `?v=18` (Audit sâu & hoàn thiện tài liệu) *(tag `v18`, commit `26d8d4e`)*
- **Tối ưu nhiệt độ CPU in-process (PDH):** Loại bỏ hoàn toàn nhánh spawn `powershell.exe` định kỳ trong `core/stats.py`, chuyển sang đọc trực tiếp qua `pdh.dll` (`ctypes`, `\Thermal Zone Information(\_TZ.TZ01)\Temperature`, chu kỳ `4s`, tự `PdhCloseQuery` khi `stop()`). Thêm cờ `ENABLE_LHM_HTTP = False` để tránh timeout `0.3s` khi chưa bật LibreHardwareMonitor.
- **Backend (`server.py`, `core/actions.py`, `core/stats.py`):**
  - Thêm 1 dòng log khởi động ngắn duy nhất (`http://<IPv4>:5000 | ADMIN: YES/NO`), đăng ký signal handler `SIGINT`/`SIGTERM` để dừng `stats_collector` sạch.
  - Chuẩn hóa cache header: `Cache-Control: no-store, no-cache, must-revalidate, max-age=0` cho `/` và `/api/*`; `public, max-age=31536000, immutable` cho `/static/*?v=`.
  - Bật `app.json.sort_keys = False` & `app.json.compact = True`; siết kiểm tra kiểu `id` và `game_mode` (trả `400` gọn gàng cho payload sai).
  - Kiểm tra quyền Admin (`_admin_checker()`) **sớm trước khi spawn PowerShell** trong `_switch_mouse()` để báo `ERR: ADMIN` tức thì.
  - Ghi bền vững `data/mouse_state.json` bằng **atomic write** (`.tmp` + `os.replace`) dưới lock.
  - Bypass system proxy (`ProxyHandler({})`) khi gọi `http://127.0.0.1:8085/data.json`.
  - Giảm `_KEY_DELAY_SEC` từ `0.006s` → `0.005s`.
  - Tinh gọn `requirements.txt` về `flask`, `psutil` (bỏ `pyautogui` không còn dùng).
  - `start_admin.bat` đã được gỡ sau đó vì dùng shortcut Admin trực tiếp.
- **Frontend (`templates/index.html`, `static/app.js` — `?v=18`):**
  - Thêm `setStyle()` diff helper trong `fitLayout()` để chỉ ghi CSS inline khi giá trị thay đổi; cache `lastGameModeUI` trong `applyGameModeUI()`; xóa mảng chết `gridButtons`.
  - Hủy timer cũ trước khi lên lịch `orientTimer1`/`orientTimer2` trong `onOrientationChange()`.
  - Chuẩn hóa công thức chia chiều cao dọc cho `fitLayout()` để tăng đơn điệu theo chiều cao màn hình (`360×540`: `grid=296px, gif=64px`; `360×640`: `grid=346px, gif=114px`).
- **Tài liệu:** Tạo mới `README.md`, `CHANGELOG.md`, đổi tên tài liệu kế hoạch gốc thành `docs/plan.md`.

## v2.x — `?v=17` *(trước khi khởi tạo Git)*
- Bỏ hẳn chữ `ONLINE`/`OFFLINE`, chỉ giữ 1 chấm tròn `#conn-dot` (`10px×10px`, `#FF5500` online / `#3E424A` offline) ở góc trên phải `.clock-box`.
- Tái cấu trúc `templates/index.html` thành 5 vùng (`#clock-box`, `#stats-box`, `#grid-box`, `#gif-stage`, `#side-dock`) với `body.is-landscape` / `body.is-portrait` và `fitLayout()` chạy 2 nhịp `orientationchange` (`150ms` + `450ms`) + `scrollTo(0, 0)`.

## v2.x — `?v=14` → `?v=16` *(trước khi khởi tạo Git)*
- **`?v=16`:** Căn giữa cụm giờ/ngày ở `.top-right`, ghim status tuyệt đối (không dùng `transform`).
- **`?v=15`:** Neo cứng `.side-dock` (`bottom: 0; padding-bottom: 6px;`) chống che nút `GAME OFF` khi xoay ngang; tăng cỡ chữ dải thông số và ngày tháng; chuẩn hóa tốc độ mạng `KB/s` / `MB/s` kèm cờ `NET_FORCE_MB`; ping timeout `1000ms` + giữ giá trị cũ khi rớt lẻ 1 gói; bổ sung đọc nhiệt độ CPU qua `http://127.0.0.1:8085/data.json`, WMI và fallback `Win32_PerfFormattedData_Counters_ThermalZoneInformation`.
- **`?v=14`:** Bỏ dòng `"BB BOX"`, gộp top-row thành 1 hàng ngang duy nhất, đổi nhãn 5 ô thông số về trắng `#E5E7EB`, nâng nút `SWITCH MOUSE` thành nút 2 dòng lớn, cắt viền rỗng `static/deck.gif` (`300×300` → `286×256`, `6 frames`, `40ms`, RGB nền `#050506`, `133.2 KB`, `opacity: 1`).

## v2 — Tái cấu trúc hiệu năng cốt lõi & đổi chuột *(trước khi khởi tạo Git)*
- Loại bỏ `pyautogui`, chuyển toàn bộ phím media/system sang Windows `ctypes.windll.user32.keybd_event` + `LockWorkStation()`.
- Thay `core/monitor.py` *(đã xóa ở `v3.1`)* bằng `core/stats.py` (1 daemon thread Smart-Idle, ngủ khi `game_mode=True` hoặc idle `15s`).
- Hạ ưu tiên tiến trình `BELOW_NORMAL_PRIORITY_CLASS`, tắt log `werkzeug` (`logging.ERROR`), an toàn `pythonw.exe` (`stdout`/`stderr` → `os.devnull`).
- Thêm `switch_mouse` dùng PowerShell `Enable-PnpDevice` / `Disable-PnpDevice` (thay `pnputil` bị lỗi mã 50), nguyên tắc Enable trước → Disable sau.
- Tối ưu ES5 (`touchstart` + `e.preventDefault()`, chống gửi đúp, optimistic UI, `xhr.timeout` + `setTimeout` abort fallback).

## v1 — Bản nền ban đầu *(lịch sử trước Git; các file v1 cũ đã được thay thế hoặc xóa ở `v3.1`)*
- Kiến trúc Flask ban đầu từng dùng `core/monitor.py` *(đã xóa ở `v3.1`)*, `pyautogui` và `requirements.txt` gồm `flask`, `psutil`, `pyautogui`.
- Lưới 3×3 (`Play/Pause`, `G-Helper Mode` thay `Next`, `Mute`, `Vol+`, `Vol-`, `Lock`, `Task Manager`, `Alt+Tab` thay `Win+D`, `Win+Shift+S`).
- Header cũ từng có chữ `"BB BOX"` và text `"ONLINE/OFFLINE"`; ảnh động gốc hiện chỉ còn bản sao lưu cục bộ `static/deck_backup.gif` (bản `deck.gif` trùng ở thư mục gốc đã xóa ở `v3.1`).
