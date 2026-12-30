# BlackBerry Box

Bảng điều khiển cảm ứng để bàn (Control Deck + Giám sát PC) chạy qua Wi-Fi LAN nội bộ, thiết kế riêng cho **BlackBerry Leap (BB10 / Via Browser)** kết nối tới laptop **Windows**.

## Cấu trúc thư mục

```text
Blackberry Box/
├── server.py               # Waitress + Flask server (HTTP/1.1 Keep-Alive, TCP_NODELAY, threads=4)
├── config.json             # Khai báo host/port, poll_interval_sec, idle_timeout_sec, danh sách 9 nút lưới 3×3
├── requirements.txt        # Runtime tối giản: flask, waitress, psutil, pycaw, comtypes, nvidia-ml-py
├── core/
│   ├── __init__.py
│   ├── actions.py          # Windows ctypes keybd_event, LockWorkStation, đổi chuột PowerShell, đổi output Pycaw
│   └── stats.py            # 1 daemon thread Smart-Idle in-process (PDH, NVML, ICMP, psutil)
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
| `GET /` | Trả giao diện HTML (`no-store`) | Render `templates/index.html` từ `config.json` (chuyển hướng `/login` nếu đã bật `pin`) |
| `GET /login` / `POST /login` | Đăng nhập PIN tùy chọn | Chỉ hoạt động khi `config.json` đặt `"pin"` khác rỗng (cookie `HttpOnly`, giới hạn 5 lần sai/60s) |
| `GET /api/stats` | Trả snapshot cache RAM (`< 1 ms`, `no-store`) | `cpu_percent`, `cpu_temp`, `gpu_percent`, `gpu_temp`, `gpu_power`, `ram_used_gb`, `ram_total_gb`, `net_down_str`, `net_up_str`, `ping_ms`, `battery`, `active_mouse`, `game_mode`, `is_admin` |
| `POST /api/game_mode` | Bật/tắt Game Mode & dừng/đánh thức luồng nền | Body: `{"enabled": true\|false}` |
| `POST /api/action` | Thực thi action Allowlist | Body: `{"id": "alt_tab"}` — trạng thái Game Mode do **server quyết định**, bỏ qua `game_mode` từ client (`400` sai kiểu, `401` chưa đăng nhập PIN, `403` ngoài Allowlist hoặc bị khóa) |

## Cách chạy nhanh

> **Lưu ý:** Tính năng đổi chuột (`SWITCH MOUSE`) yêu cầu quyền **Administrator** để chạy `Enable-PnpDevice` / `Disable-PnpDevice`. Khi khởi động, server in đúng 1 dòng trạng thái:
> `BlackBerry Box running: http://<IPv4>:5000 | ADMIN: YES/NO | GPU: ON/OFF | PIN: ON/OFF`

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
| `enable_gpu_poll` | `config.json` | `true` (cấu hình hiện tại) | `false`: bỏ qua cả `pynvml` lẫn `nvidia-smi`; `true`: poll GPU định kỳ, hiện khoảng mỗi `4.5s` |
| `game_mode_default` | `config.json` | `false` | Trạng thái Game Mode mặc định khi khởi động server |
| `pin` | `config.json` | `""` | Mã PIN tùy chọn; để trống nếu chỉ dùng trong LAN tin cậy, đặt chuỗi bất kỳ để bật xác thực `/login` & `X-BBBOX-PIN` |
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

## Bảo vệ mạng LAN

- Mặc định server nghe trên `0.0.0.0:5000` để thiết bị trong LAN kết nối được, và `pin` đang để trống (`""`) để thao tác nhanh trong mạng nhà tin cậy.
- **Trước khi dùng ngoài LAN tin cậy (Wi-Fi công cộng/chia sẻ):**
  1. Đặt `"pin"` trong `config.json` (ví dụ chuỗi số/ký tự riêng). Mọi request tới `/` và `/api/*` sẽ yêu cầu đăng nhập tại `/login` (cookie `HttpOnly; SameSite=Lax`, giới hạn `5` lần sai / `60s` mỗi IP) hoặc header `X-BBBOX-PIN`.
  2. Giới hạn Windows Firewall chỉ cho phép cổng `5000` trên profile **Private Network**.
  3. Nếu chỉ test cục bộ trên máy host, đổi `"host": "127.0.0.1"`.
- **Game Mode:** Trạng thái `game_mode` do **server kiểm soát** (`POST /api/game_mode`); request `POST /api/action` không thể tự gửi `"game_mode": false` để vượt khóa.

## Ràng buộc kỹ thuật (Technical Guardrails)

- **JavaScript ES5 thuần (`static/app.js`):** Chỉ dùng `var`, `function`, `XMLHttpRequest`, `JSON.parse`. Tránh `let`, `const`, `=>`, `fetch`, `Promise`, `class`, template literal để tương thích trình duyệt cũ.
- **CSS tương thích Android 4.3 WebKit (`static/style.css`):** Dùng `display: table` và `position: absolute`. Tránh CSS Grid, Flexbox, `--var`, `filter`, `box-shadow`, `transition`, `transform`, `100vh`/`dvh`/`vw`. Giữ `opacity: 1` trên `.deck-gif`.
- **Subprocess an toàn:** Lệnh ngoài (`powershell` và nhánh fallback `nvidia-smi`) dùng list đối số, `shell=False`, `creationflags=0x08000000` (`CREATE_NO_WINDOW`) và có `timeout`. Ping dùng Windows ICMP API in-process.
- **Đổi chuột an toàn:** Luôn `Enable-PnpDevice` thiết bị mới thành công rồi mới `Disable-PnpDevice` thiết bị cũ; không nhận Device Instance Path từ client.
- **Cache-busting:** Mỗi khi sửa `style.css`, `app.js`, icons hoặc `deck.gif`, tăng đồng bộ `?v=` trong `templates/index.html` (hiện tại: **`?v=20`**).

## Troubleshooting

- **`ERR: ADMIN` khi đổi chuột:** Server chưa chạy bằng quyền Administrator (`ADMIN: NO`). Chạy lại với quyền Administrator.
- **`ERR: MOUSE`:** Kiểm tra Device Instance Path trong Device Manager hoặc kết nối thiết bị đích. Dự án dùng PowerShell `Enable-PnpDevice` / `Disable-PnpDevice` thay cho `pnputil`.
- **CPU hiện `--°C`:** Kiểm tra thermal zone counter trên máy hoặc bật LibreHardwareMonitor cổng `8085` (`ENABLE_LHM_HTTP = True`).
- **Ping hiện `--ms`:** Mạng chặn ICMP tới `PING_TARGET` hoặc rớt gói; có thể đổi sang IP router LAN.
- **GPU hiện `--%` / `--°C·--W`:** `enable_gpu_poll` hiện là `true` trong `config.json`; đặt thành `false` để bỏ qua NVML và `nvidia-smi`, hoặc kiểm tra NVML/driver nếu muốn tiếp tục theo dõi GPU.
- **Lỗi `401 Unauthorized`:** Đã bật `"pin"` trong `config.json`; đăng nhập tại `/login` hoặc gửi header `X-BBBOX-PIN`.
- **Giao diện không đổi sau khi sửa file tĩnh:** Tăng `?v=` trong `templates/index.html` rồi tải lại trang.
