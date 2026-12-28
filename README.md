# BlackBerry Box

Bảng điều khiển cảm ứng để bàn (Control Deck + Giám sát PC) chạy qua Wi-Fi LAN nội bộ, thiết kế riêng cho **BlackBerry Leap (BB10 / Via Browser)** kết nối tới laptop **Windows**.

## Cấu trúc thư mục

```text
Blackberry Box/
├── server.py               # Flask server (threaded=True, BELOW_NORMAL_PRIORITY_CLASS, cache headers)
├── config.json             # Khai báo host/port, poll_interval_sec, idle_timeout_sec, danh sách 9 nút lưới 3×3
├── requirements.txt        # Runtime tối giản: flask, psutil, pycaw, comtypes
├── core/
│   ├── __init__.py
│   ├── actions.py          # Windows ctypes keybd_event, LockWorkStation, đổi chuột PowerShell, đổi output Pycaw
│   ├── stats.py            # 1 daemon thread Smart-Idle (CPU, GPU, RAM, NET KB/s-MB/s, Ping, Battery, CPU Temp)
│   └── monitor.py          # Module legacy từ v1.0 (không còn được server.py import)
├── data/
│   ├── mouse_state.json    # Lưu trạng thái thiết bị chuột hiện tại bằng atomic write (ignored trong Git)
│   └── audio_state.json    # Lưu output âm thanh (Speakers ↔ output gần nhất, ignored trong Git)
├── templates/
│   └── index.html          # Giao diện dual-orientation (?v=20)
├── static/
│   ├── style.css           # Industrial Matte Black CSS thuần table/absolute (không Grid/Flex/--var)
│   ├── app.js              # JavaScript ES5 thuần (touchstart, DOM diffing, fitLayout 2 chế độ)
│   ├── icons/              # Bộ icon nét đơn sắc local từ Lucide (nút bấm, thông số, giờ/ngày)
│   └── deck.gif            # Ảnh động trang trí tối ưu (nền #050506, RGB, 40ms/frame)
├── docs/
│   └── plan.md             # Tài liệu kế hoạch gốc v1
├── README.md
└── CHANGELOG.md
```

## Tính năng & API endpoints

- **Lưới 3×3 (9 nút Allowlist từ `config.json`):**
  - `safe_in_game: true`: `Play/Pause`, `G-Helper Mode` (chuyển chế độ hiệu năng xoay vòng), `Mute`, `Vol+`, `Vol-`.
  - `safe_in_game: false` (chấm cam `#FF5500` khi bật Game Mode): `Lock`, `Task Manager`, `Switch App` (`Alt+Tab`), `Screenshot` (`Win+Shift+S`).
- **Tiện ích cột phải / cụm đáy:** Đồng hồ số + ngày tháng căn giữa, dot tròn báo trạng thái (`#FF5500` online / xám tối offline), ảnh động `#deckGif`, nút `OUTPUT` (chuyển loa ↔ tai nghe/output dùng gần nhất qua Pycaw, dùng được cả khi Game Mode bật), nút `SWITCH MOUSE` 2 dòng, nút `GAME OFF` / `GAME ON`.
  - Nếu cắm tai nghe mới, chọn thiết bị đó **một lần trong Windows (`Win+Ctrl+V`)** rồi bấm `OUTPUT` để nút ghi nhớ và chuyển qua lại với Speakers.
  - Không thêm polling, timer hay luồng nền cho audio.
- **Giám sát PC (Smart-Idle):** Tự ngủ hoàn toàn khi `game_mode=true` hoặc sau `15s` không có request `/api/stats`.

| Method & Endpoint | Chức năng | Payload / Phản hồi chính |
| :--- | :--- | :--- |
| `GET /` | Trả giao diện HTML (`no-store`) | Render `templates/index.html` từ `config.json` |
| `GET /api/stats` | Trả snapshot cache RAM (`< 1 ms`, `no-store`) | `cpu_percent`, `cpu_temp`, `gpu_percent`, `gpu_temp`, `gpu_power`, `ram_used_gb`, `ram_total_gb`, `net_down_str`, `net_up_str`, `ping_ms`, `battery`, `active_mouse`, `game_mode`, `is_admin` |
| `POST /api/game_mode` | Bật/tắt Game Mode & dừng/đánh thức luồng nền | Body: `{"enabled": true\|false}` |
| `POST /api/action` | Thực thi action Allowlist | Body: `{"id": "alt_tab", "game_mode": false}` (`400` nếu payload sai kiểu, `403` nếu ngoài Allowlist hoặc bị khóa) |

## Cách chạy nhanh

> **Lưu ý:** Tính năng đổi chuột (`SWITCH MOUSE`) yêu cầu quyền **Administrator** để chạy `Enable-PnpDevice` / `Disable-PnpDevice`. Khi khởi động, server in đúng 1 dòng trạng thái:
> `BlackBerry Box running: http://<IPv4>:5000 | ADMIN: YES/NO`

- **Cách 1:** Chạy trực tiếp bằng shortcut đã bật sẵn quyền **Administrator**.
- **Cách 2 (PowerShell Run as Administrator):**
  ```powershell
  cd "<thư-mục-dự-án>"
  .\.venv\Scripts\python.exe server.py
  ```
- Mở `http://<IPv4-host>:5000` trên thiết bị trong cùng mạng LAN.

## Bảng cấu hình tùy chỉnh

| Hằng số / Khóa | Vị trí | Mặc định | Ý nghĩa |
| :--- | :--- | :--- | :--- |
| `host` / `port` | `config.json` | `"0.0.0.0"` / `5000` | Địa chỉ và cổng lắng nghe LAN |
| `poll_interval_sec` | `config.json` | `2.5` | Chu kỳ poll `/api/stats` (giây) |
| `idle_timeout_sec` | `config.json` | `15` | Tự ngủ Smart-Idle khi không có request |
| `PING_TARGET` | `core/stats.py` | `"1.1.1.1"` | Có thể đổi sang IP router LAN hoặc DNS khác |
| `NET_FORCE_MB` | `core/stats.py` | `False` | `False`: tự đổi `KB/s` ↔ `MB/s`; `True`: luôn hiện `MB/s` |
| `ENABLE_LHM_HTTP` | `core/stats.py` | `False` | Đổi `True` nếu bật LibreHardwareMonitor cổng `8085` |
| `LHM_HTTP_URL` | `core/stats.py` | `"http://127.0.0.1:8085/data.json"` | Remote Web Server của LibreHardwareMonitor (chỉ localhost) |
| `MOUSE_ATK_R1_ID` / `MOUSE_M348_ID` | `core/actions.py` | `r"HID\..."` | Device Instance Path của 2 chuột cần đổi (thay theo máy của bạn) |

## Nguồn đọc nhiệt độ CPU

Mặc định `core/stats.py` đọc nhiệt độ CPU **in-process qua Windows PDH (`pdh.dll` / `ctypes`)** — không spawn PowerShell, không cần cài thêm phần mềm nền.

Thứ tự ưu tiên:
1. **LibreHardwareMonitor HTTP** (tùy chọn, chỉ chạy khi đổi `ENABLE_LHM_HTTP = True`, gọi `127.0.0.1:8085/data.json` với timeout `0.3s`).
2. **WMI** `root\LibreHardwareMonitor` / `root\OpenHardwareMonitor` (nếu môi trường có sẵn gói `wmi`).
3. **Windows PDH in-process:** `\Thermal Zone Information(\_TZ.TZ01)\Temperature` (tự enum instance đầu tiên nếu khác tên).

## Ràng buộc kỹ thuật (Technical Guardrails)

- **JavaScript ES5 thuần (`static/app.js`):** Chỉ dùng `var`, `function`, `XMLHttpRequest`, `JSON.parse`. Tránh `let`, `const`, `=>`, `fetch`, `Promise`, `class`, template literal để tương thích trình duyệt cũ.
- **CSS tương thích Android 4.3 WebKit (`static/style.css`):** Dùng `display: table` và `position: absolute`. Tránh CSS Grid, Flexbox, `--var`, `filter`, `box-shadow`, `transition`, `transform`, `100vh`/`dvh`/`vw`. Giữ `opacity: 1` trên `.deck-gif`.
- **Subprocess an toàn:** Mọi lệnh gọi ngoài (`powershell`, `nvidia-smi`, `ping`) dùng list đối số, `shell=False`, `creationflags=0x08000000` (`CREATE_NO_WINDOW`) và có `timeout`.
- **Đổi chuột an toàn:** Luôn `Enable-PnpDevice` thiết bị mới thành công rồi mới `Disable-PnpDevice` thiết bị cũ; không nhận Device Instance Path từ client.
- **Cache-busting:** Mỗi khi sửa `style.css`, `app.js`, icons hoặc `deck.gif`, tăng đồng bộ `?v=` trong `templates/index.html` (hiện tại: **`?v=20`**).

## Troubleshooting

- **`ERR: ADMIN` khi đổi chuột:** Server chưa chạy bằng quyền Administrator (`ADMIN: NO`). Chạy lại với quyền Administrator.
- **`ERR: MOUSE`:** Kiểm tra Device Instance Path trong Device Manager hoặc kết nối thiết bị đích. Dự án dùng PowerShell `Enable-PnpDevice` / `Disable-PnpDevice` thay cho `pnputil`.
- **CPU hiện `--°C`:** Kiểm tra thermal zone counter trên máy hoặc bật LibreHardwareMonitor cổng `8085` (`ENABLE_LHM_HTTP = True`).
- **Ping hiện `--ms`:** Mạng chặn ICMP tới `PING_TARGET` hoặc rớt gói; có thể đổi sang IP router LAN.
- **Giao diện không đổi sau khi sửa file tĩnh:** Tăng `?v=` trong `templates/index.html` rồi tải lại trang.
