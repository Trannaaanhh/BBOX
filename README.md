# BlackBerry Box

Bảng điều khiển cảm ứng để bàn (Control Deck + Giám sát PC) chạy qua Wi-Fi LAN nội bộ, thiết kế riêng cho **BlackBerry Leap (BB10 10.3.3 / Via Browser Android 4.3 WebKit)** kết nối tới laptop **ASUS ROG Strix G15 G513IE (AMD Ryzen 7 4800H / NVIDIA RTX 3050 Ti / Windows 11)**.

## Cấu trúc thư mục thực tế

```text
Blackberry Box/
├── server.py               # Flask server (threaded=True, BELOW_NORMAL_PRIORITY_CLASS, cache headers)
├── config.json             # Khai báo host/port, poll_interval_sec, idle_timeout_sec, danh sách 9 nút lưới 3×3
├── requirements.txt        # Tối giản runtime: flask, psutil
├── core/
│   ├── __init__.py
│   ├── actions.py          # Windows ctypes keybd_event, LockWorkStation, đổi chuột PowerShell PnpDevice
│   ├── stats.py            # 1 daemon thread Smart-Idle (CPU, GPU, RAM, NET KB/s-MB/s, Ping, Battery, CPU Temp)
│   └── monitor.py          # Module legacy từ v1.0 (không còn được server.py import)
├── data/
│   └── mouse_state.json    # Lưu bền vững active_mouse ("atk_r1" / "m348") bằng atomic write
├── templates/
│   └── index.html          # Giao diện dual-orientation (?v=18)
├── static/
│   ├── style.css           # Industrial Matte Black CSS thuần table/absolute (không Grid/Flex/--var)
│   ├── app.js              # JavaScript ES5 thuần (touchstart, DOM diffing, fitLayout 2 chế độ)
│   ├── deck.gif            # GIF tối ưu (286×256, 6 frames, 40ms/frame, nền #050506, RGB, 133.2 KB)
│   ├── deck_backup.gif     # Bản GIF gốc sao lưu (300×300, RGBA, 171.93 KB)
│   └── viabrowser.apk      # APK Via Browser dùng cho BB10
├── docs/
│   └── plan.md             # Tài liệu kế hoạch gốc v1
├── README.md
└── CHANGELOG.md
```

## Tính năng & API endpoints

- **Lưới 3×3 (9 nút Allowlist từ `config.json`):**
  - `safe_in_game: true`: `play_pause` (`Play/Pause`), `ghelper_mode` (`G-Helper Mode`: `Ctrl+Shift+Alt+F5`, xoay vòng `Silent` / `Balanced` / `Turbo`), `mute` (`Mute`), `vol_up` (`Vol+`), `vol_down` (`Vol-`).
  - `safe_in_game: false` (chấm `#FF5500` khi bật Game Mode): `lock` (`Lock`), `task_manager` (`Task Manager`: `Ctrl+Shift+Esc`), `alt_tab` (`Alt+Tab`), `win_shift_s` (`Win+Shift+S`).
- **Tiện ích cột phải / cụm đáy:** Đồng hồ số + ngày tháng căn giữa, dot tròn báo trạng thái (`#FF5500` online / xám tối offline), ảnh động `#deckGif`, Pomodoro `25:00` (`START`/`PAUSE`/`RESET` local JS), nút `SWITCH MOUSE` 2 dòng (`ATK R1` ↔ `M348`), nút `GAME OFF` / `GAME ON`.
- **Giám sát PC (Smart-Idle):** Tự ngủ hoàn toàn khi `game_mode=true` hoặc sau `15s` không có request `/api/stats`.

| Method & Endpoint | Chức năng | Payload / Phản hồi chính |
| :--- | :--- | :--- |
| `GET /` | Trả giao diện HTML (`no-store`) | Render `templates/index.html` từ `config.json` |
| `GET /api/stats` | Trả snapshot cache RAM (`< 1 ms`, `no-store`) | `cpu_percent`, `cpu_temp`, `gpu_percent`, `gpu_temp`, `gpu_power`, `ram_used_gb`, `ram_total_gb`, `net_down_str`, `net_up_str`, `ping_ms`, `battery`, `active_mouse`, `game_mode`, `is_admin` |
| `POST /api/game_mode` | Bật/tắt Game Mode & dừng/đánh thức luồng nền | Body: `{"enabled": true\|false}` |
| `POST /api/action` | Thực thi action Allowlist | Body: `{"id": "alt_tab", "game_mode": false}` (`400` nếu payload sai kiểu, `403` nếu ngoài Allowlist hoặc bị khóa) |

## Cách chạy nhanh

> **Quan trọng:** Tính năng đổi chuột (`SWITCH MOUSE`) yêu cầu quyền **Administrator** để chạy `Enable-PnpDevice` / `Disable-PnpDevice`. Khi server khởi động sẽ in đúng 1 dòng trạng thái:
> `BlackBerry Box running: http://<IPv4>:5000 | ADMIN: YES/NO`

- **Cách 1 (khuyên dùng):** Chạy trực tiếp bằng shortcut đã bật sẵn quyền **Administrator**.
- **Cách 2 (PowerShell Run as Administrator):**
  ```powershell
  cd "D:\TheGioiLapTrinh\Blackberry Box"
  .\.venv\Scripts\python.exe server.py
  ```
- Mở `http://<IPv4-laptop>:5000` trên BlackBerry Leap (LAN hiện tại: `http://192.168.1.68:5000`).

## Bảng cấu hình tùy chỉnh

| Hằng số / Khóa | Vị trí | Mặc định | Ý nghĩa |
| :--- | :--- | :--- | :--- |
| `host` / `port` | `config.json` | `"0.0.0.0"` / `5000` | Địa chỉ và cổng lắng nghe LAN |
| `poll_interval_sec` | `config.json` | `2.5` | Chu kỳ poll `/api/stats` (giây) |
| `idle_timeout_sec` | `config.json` | `15` | Tự ngủ Smart-Idle khi không có request |
| `PING_TARGET` | `core/stats.py` | `"1.1.1.1"` | Đổi `"192.168.1.1"` để ping router LAN (1–3ms) hoặc `"8.8.8.8"` |
| `NET_FORCE_MB` | `core/stats.py` | `False` | `False`: tự đổi `KB/s` ↔ `MB/s`; `True`: luôn hiện `MB/s` |
| `ENABLE_LHM_HTTP` | `core/stats.py` | `False` | Đổi `True` nếu bật LibreHardwareMonitor cổng `8085` |
| `LHM_HTTP_URL` | `core/stats.py` | `"http://127.0.0.1:8085/data.json"` | Remote Web Server của LibreHardwareMonitor (chỉ localhost) |
| `MOUSE_ATK_R1_ID` | `core/actions.py` | `r"HID\VID_1D57&PID_FA60&MI_01\8&14a07f88&0&0000"` | Device Instance Path chuột Attack Shark R1 (raw string) |
| `MOUSE_M348_ID` | `core/actions.py` | `r"HID\VID_32C2&PID_0066&MI_01&Col01\8&29b4e88&0&0000"` | Device Instance Path chuột M348 Pro (raw string) |

## Tùy chọn hiện nhiệt độ CPU Ryzen chính xác hơn (LibreHardwareMonitor)

Hiện `core/stats.py` đọc nhiệt độ CPU mặc định **in-process qua Windows PDH (`pdh.dll` / `ctypes`)** — **0 subprocess PowerShell**, chu kỳ nhẹ `4s`.
Thứ tự ưu tiên:
1. `http://127.0.0.1:8085/data.json` (chỉ chạy khi đổi `ENABLE_LHM_HTTP = True`, ưu tiên `Core (Tctl/Tdie)` → `CPU Package` → node CPU đầu tiên, bypass proxy, timeout `0.3s`).
2. WMI `root\LibreHardwareMonitor` / `root\OpenHardwareMonitor` (chỉ chạy nếu `.venv` có sẵn gói `wmi`).
3. **PDH in-process:** `\Thermal Zone Information(\_TZ.TZ01)\Temperature` (tự enum instance đầu tiên nếu khác tên, chạy không cần Admin, đóng handle sạch bằng `PdhCloseQuery` khi `stop()`).

Nếu muốn đọc đúng `Tctl/Tdie` từ nhân Ryzen: mở **LibreHardwareMonitor** (*Run as administrator*) → **Options → Remote Web Server → Run** (cổng `8085`), rồi đổi `ENABLE_LHM_HTTP = True` trong `core/stats.py`.

## Technical Guardrails (Ràng buộc kỹ thuật bắt buộc)

- **JavaScript ES5 nghiêm ngặt (`static/app.js`):** Chỉ dùng `var`, `function`, `XMLHttpRequest`, `JSON.parse`. **Cấm** `let`, `const`, `=>`, `fetch`, `Promise`, `class`, template literal (backtick).
- **CSS tương thích Android 4.3 WebKit (`static/style.css`):** Dùng `display: table` và `position: absolute`. **Cấm** CSS Grid, Flexbox, `--var`, `filter`, `box-shadow`, `transition`, `transform`, `100vh`/`dvh`/`vw`. Giữ `opacity: 1` trên `.deck-gif`.
- **Subprocess an toàn:** Mọi lệnh gọi `powershell`, `nvidia-smi`, `ping` bắt buộc dùng list đối số, `shell=False`, `creationflags=0x08000000` (`CREATE_NO_WINDOW`) và có `timeout`.
- **Đổi chuột an toàn:** Luôn `Enable-PnpDevice` chuột mới thành công (`returncode == 0`) rồi mới `Disable-PnpDevice` chuột cũ. Không bao giờ dùng `pnputil` (lỗi mã 50) và không nhận Device Instance Path từ client.
- **Cache-busting:** Mỗi khi sửa `style.css`, `app.js` hoặc `deck.gif`, tăng đồng bộ query string `?v=` trong `templates/index.html` (hiện tại: **`?v=18`**).

## Troubleshooting

- **`ERR: ADMIN` khi bấm `SWITCH MOUSE`:** Server chưa chạy bằng quyền Administrator. Đóng tiến trình cũ và chạy lại bằng shortcut Admin hoặc PowerShell quyền Administrator (kiểm tra dòng khởi động hiện `ADMIN: YES`).
- **`ERR: MOUSE`:** Kiểm tra mã Device Instance Path trong Device Manager hoặc pin/dongle USB của chuột đích đang cắm. Dự án dùng PowerShell `Enable-PnpDevice`/`Disable-PnpDevice` thay cho `pnputil` (vì `pnputil` trả lỗi mã 50 trên OS này).
- **CPU hiện `--°C`:** Kiểm tra `Win32_PerfFormattedData_Counters_ThermalZoneInformation` hoặc bật LibreHardwareMonitor cổng `8085`.
- **Ping hiện `--ms`:** Thiết bị chặn ICMP tới `1.1.1.1` hoặc rớt mạng; thử đổi `PING_TARGET = "192.168.1.1"` trong `core/stats.py`.
- **Giao diện không đổi sau khi sửa CSS/JS/GIF:** Tăng `?v=` trong `templates/index.html` (do `/static/*?v=` đặt `Cache-Control: public, max-age=31536000, immutable`) rồi đóng/mở lại tab trên Via Browser.
- **Bố cục lệch khi xoay ngang/dọc trên BB10:** Tải lại trang để `fitLayout()` chạy 2 nhịp `orientationchange` (`150ms` + `450ms`) kèm `window.scrollTo(0, 0)`.
