# BlackBerry Box — Tài liệu Kế hoạch Kỹ thuật & Triển khai

> **Lưu ý cập nhật:** Đây là tài liệu kế hoạch gốc giai đoạn v1 (giữ lại để tham khảo). Kiến trúc, cấu hình, API, bảo mật LAN và lịch sử thay đổi mới nhất (**`v3.2`** / **`?v=20`**) xem tại [README.md](../README.md) và [CHANGELOG.md](../CHANGELOG.md). Các file v1 như `core/monitor.py`, `pyautogui`, `core/audio.py` hay `start_silent.pyw` trong bản kế hoạch này không còn khớp với cấu trúc hiện tại.

> **Tên dự án:** BlackBerry Box (`bbbox`)
> **Thiết bị hiển thị:** BlackBerry Leap (STR100-2, BlackBerry OS 10.3.3.2137)
> **Máy chủ (Host):** Laptop Windows (ASUS ROG Strix G15)
> **Mục tiêu:** Biến BlackBerry Leap thành bảng điều khiển cảm ứng để bàn (Control Deck + Giám sát PC cơ bản) chạy qua Wi-Fi LAN nội bộ, không cần `winget`, `adb`, Android Runtime hay chứng chỉ HTTPS.

---

## 1. Tổng quan & Phạm vi dự án (Scope)

| Hạng mục                             | Trong phạm vi (Làm)                                                                                                  | Ngoài phạm vi (Bỏ qua)                                                                  |
| :------------------------------------- | :--------------------------------------------------------------------------------------------------------------------- | :----------------------------------------------------------------------------------------- |
| **Giám sát PC**                | CPU %, RAM %, Ổ cứng %, Tốc độ mạng, Uptime, Pin laptop; GPU (tùy chọn, có cơ chế nghỉ)                    | Đọc cảm biến sâu bo mạch chủ (nếu không mở LibreHardwareMonitor)                 |
| **Điều khiển (Control Deck)** | Play/Pause, **G-Helper Mode** (Silent / Balanced / Turbo), Mute, Volume ±, mở app/URL, phím tắt hệ thống, nút **Game Lock** chống bấm nhầm | Hook sâu vào AI Coding (Claude Code, Codex, Antigravity...), trình kéo thả 153 widget |
| **Tiện ích hằng ngày**       | Đồng hồ số, hẹn giờ Pomodoro (chạy hoàn toàn bằng JS trên BB10), ghi chú nhanh (lưu file JSON)            | Slack, Home Assistant, MQTT, máy in 3D                                                    |
| **Cài đặt & Vận hành**      | Chạy trong `.venv` Python riêng, tùy biến nút bằng `config.json`, chạy ngầm qua `.pyw`                   | Cài global service, `winget`, `adb`, tài khoản đám mây                           |

---

## 2. Kiến trúc & Cấu trúc thư mục

Hệ thống chạy theo mô hình **Client–Server HTTP thuần trong mạng LAN**: laptop chạy web server cục bộ tại `http://<IPv4-laptop>:5000`, BlackBerry Leap mở địa chỉ đó bằng trình duyệt mặc định của BB10 và ghim ra màn hình chính (*Add to Home Screen*).

```text
blackberry-box/
├── config.json          # Khai báo nút bấm, đường dẫn app, PIN, chu kỳ poll
├── data/
│   └── notes.json       # Lưu ghi chú / checklist nhanh (v1.1)
├── templates/
│   └── index.html       # Giao diện 1 file duy nhất (HTML + CSS + ES5 JS)
├── static/
│   ├── style.css        # CSS tối ưu cho màn hình 5" tỷ lệ 16:9 (dọc/ngang)
│   └── app.js           # JavaScript ES5 thuần (dùng XMLHttpRequest)
├── core/
│   ├── monitor.py       # Luồng thu thập thông số (Smart-Idle + cache)
│   ├── actions.py       # Bộ thực thi phím/media/app theo Allowlist ID
│   └── audio.py         # Điều khiển âm lượng Windows (pycaw an toàn đa luồng)
├── server.py            # Flask server, API endpoints, kiểm tra PIN/LAN
├── start_silent.pyw     # Script khởi chạy ngầm không hiện cửa sổ CMD
└── requirements.txt     # Danh sách thư viện tối thiểu
```

### Thư viện Python dự kiến (cài gọn trong `.venv`)

* `flask`: Web server nhẹ (`threaded=True`).
* `psutil`: Đọc CPU, RAM, ổ cứng, mạng, pin.
* `pyautogui` (hoặc `ctypes.windll.user32.keybd_event`): Gửi phím media/tổ hợp phím.
* `pycaw` + `comtypes` *(tùy chọn)*: Đọc % âm lượng hiện tại và chỉnh thanh kéo Volume.
* `nvidia-ml-py` *(tùy chọn, import qua `pynvml`)*: Đọc GPU trực tiếp từ driver mà không gọi subprocess `nvidia-smi`.

---

## 3. Ngân sách hiệu năng & Quy tắc tối ưu cho ROG Strix G15

Mục tiêu cốt lõi: **không gây micro-stutter hay tụt FPS** khi chơi game nặng.

* **RAM mục tiêu:** `25 – 40 MB` (nhẹ hơn một tab trình duyệt trống).
* **CPU mục tiêu:** trung bình `< 0.5%` khi màn hình BB10 đang mở, và **`~0.0%` khi nghỉ**.
* **Cơ chế Smart-Idle Collector:**
  * Chỉ dùng **1 background thread** duy nhất thu thập thông số mỗi `2 – 3 giây` rồi ghi vào biến cache trong RAM. Khi BB10 gọi `/api/stats`, server trả ngay dữ liệu cache (độ trễ `< 5 ms`), không chặn luồng bằng `psutil.cpu_percent(interval=1)`.
  * Nếu sau **15 giây** không có request nào từ BB10 (khi tắt màn hình hoặc rời bàn), thread tự chuyển sang trạng thái ngủ hoàn toàn cho đến khi có kết nối mới.
* **Tôn trọng chế độ GPU trên G-Helper:**
  * Không gọi lệnh `nvidia-smi` lặp lại để tránh spawn tiến trình mới gây khựng hình.
  * `StatsCollector` mặc định tắt GPU nếu không nhận cấu hình; `config.json` hiện đặt `enable_gpu_poll: true`. Khi đặt `false`, `core/stats.py` **bỏ qua hoàn toàn cả `pynvml` (`nvml.dll`) lẫn `nvidia-smi`** (không import `pynvml`, không đánh thức GPU rời khi máy ở chế độ Eco). Khi bật, collector poll GPU khoảng mỗi `4.5s` (ưu tiên `pynvml`, chỉ fallback `nvidia-smi` nếu cần).
* **Xử lý COM thread-safe cho `pycaw`:**
  * Waitress xử lý request đa luồng; `core/actions.py` bọc các lệnh Pycaw bằng `comtypes.CoInitialize()` / `CoUninitialize()` và khóa audio.
* **Chế độ Game Lock chống bấm nhầm:**
  * Trên giao diện BB10 có nút gạt **Game Mode**: khi bật, các nút nguy hiểm lúc đang combat (`Alt+Tab`, `Lock`, `Task Manager`, `Win+Shift+S`) sẽ bị khóa tạm thời, chỉ giữ lại các nút an toàn cấp hệ thống (`Play/Pause`, `G-Helper Mode`, `Volume`, `Mute`).

---

## 4. Đặc tả tính năng & Hợp đồng API

### Phân chia phiên bản

* **v1.0 (Bản cốt lõi chạy ngay):** Thanh CPU/RAM/Mạng/Pin, lưới nút bấm Media + Volume + Mở app + Phím tắt + Game Lock, đồng hồ số + Pomodoro client-side, xác thực Allowlist & PIN tùy chọn.
* **v1.1 (Mở rộng sau khi v1.0 ổn định):** Ghi chú nhanh lưu `notes.json`, thanh trượt âm lượng chính xác (qua `pycaw`), đọc GPU qua `pynvml` (tùy chọn), danh sách 5 tiến trình ăn RAM/CPU nhiều nhất.

### Hợp đồng API cục bộ

| Method & Endpoint                        | Chức năng                                  | Dữ liệu trao đổi                                                                                                                         |
| :--------------------------------------- | :------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------- |
| `GET /`                                | Trả trang giao diện BlackBerry Box         | HTML tĩnh + dữ liệu cấu hình nút từ `config.json`                                                                                   |
| `GET /api/stats`                       | Lấy snapshot thông số PC từ cache        | JSON: `cpu`, `ram`, `disk`, `net_up_kbps`, `net_down_kbps`, `battery`, `uptime`, `volume` (tùy chọn), `gpu` (tùy chọn) |
| `POST /api/action`                     | Thực thi 1 hành động đã khai báo sẵn | Body: `{"id": "mute"}` — server đối chiếu đúng ID trong `config.json` rồi mới chạy                                              |
| `GET /api/notes` / `POST /api/notes` | *(v1.1)* Đọc/lưu ghi chú ngắn         | JSON list ghi chú ngắn, ghi atomic vào `data/notes.json`                                                                                |

---

## 5. Tương thích BlackBerry 10 & Bảo mật mạng LAN

### Ràng buộc kỹ thuật cho trình duyệt BB10

* **JavaScript chuẩn ES5 nghiêm ngặt:** Chỉ dùng `var`, `function()`, `XMLHttpRequest`, `JSON.parse`. **Tuyệt đối không dùng** `fetch()`, `let`/`const`, arrow function (`=>`), template literal, `class`, hay Promise.
* **CSS an toàn:** Không phụ thuộc CSS Grid hay biến CSS (`--var`). Dùng bố cục bảng/`inline-block` kèm `box-sizing: border-box` và nút bấm chiều cao tối thiểu `56–72px` cho màn hình 5 inch (hỗ trợ cả xoay dọc và ngang).
* **Tối ưu phần cứng BB Leap:** Tự dừng `setInterval` gọi API khi trang không hoạt động hoặc giảm tần suất nếu phản hồi chậm; tránh animation nặng/`box-shadow` mờ để máy đỡ nóng.

### Bảo mật & Lưu ý thiết bị

* **Nguyên tắc Allowlist:** Điện thoại chỉ gửi mã hành động (`id`), tuyệt đối không gửi lệnh CMD/PowerShell thô từ trình duyệt lên máy tính để chặn nguy cơ thực thi lệnh trái phép (RCE).
* **Tường lửa, PIN & Game Mode:** Chỉ mở cổng `5000` trên cấu hình **Private Network** của Windows Firewall. Khi đặt mã `"pin"` trong `config.json`, `server.py` (từ `v3.2`) yêu cầu đăng nhập `/login` (cookie `HttpOnly`, kèm header `X-BBBOX-PIN` và giới hạn thử sai). Trạng thái **Game Mode** trong `POST /api/action` được kiểm soát bởi server, bỏ qua cờ `game_mode` do client gửi lên.
* **IP tĩnh trong LAN:** Nên gán cố định IPv4 nội bộ cho laptop trên router Wi-Fi (DHCP reservation) để link đã ghim trên BB Leap không bị đổi sau khi khởi động lại.
* **Lưu ý phần cứng BlackBerry Leap:**
  * Không bấm Wipe/Reset máy khi tài khoản BlackBerry ID cũ chưa được gỡ.
  * Kiểm tra *Settings → Display → Screen Timeout* trên BB10 để chỉnh thời gian sáng màn hình tối đa phù hợp khi đặt bàn làm việc.

---

## 6. Lộ trình triển khai & Checklist kiểm thử

### Các bước dựng & chạy

1. **Giai đoạn 1 — Khởi tạo môi trường:** Tạo thư mục `blackberry-box/`, tạo `.venv`, cài `requirements.txt` và cấu hình `config.json`.
2. **Giai đoạn 2 — Backend & Frontend v1.0:** Viết `core/monitor.py`, `core/actions.py`, `server.py`, và giao diện ES5 tối ưu cho BB10.
3. **Giai đoạn 3 — Kết nối & Tinh chỉnh:** Mở cổng Firewall Private, kiểm tra trực tiếp trên trình duyệt của BlackBerry Leap, ghim icon ra màn hình chính (*Add to Home Screen*).
4. **Giai đoạn 4 — Tự khởi động & Mở rộng v1.1:** Thêm `start_silent.pyw` vào `shell:startup`, sau đó bổ sung Notes / Volume slider / GPU cache nếu cần.

### Checklist nghiệm thu

| Mã test        | Kịch bản kiểm thử                                              | Kết quả mong đợi                                                                                        |
| :-------------- | :----------------------------------------------------------------- | :---------------------------------------------------------------------------------------------------------- |
| **TC-01** | Mở `http://IPv4:5000` trên trình duyệt mặc định BB10      | Giao diện hiện đúng lưới nút bấm, không vỡ layout ở cả chế độ dọc và ngang, không lỗi JS |
| **TC-02** | Quan sát thông số CPU/RAM/Mạng trong 60 giây                  | Số nhảy đều mỗi 2–3 giây, khớp tương đối với Task Manager trên Windows                        |
| **TC-03** | Bấm nút Volume ±, Mute, Play/Pause khi đang nghe nhạc         | Âm lượng và media trên laptop phản hồi gần như tức thì (`< 300 ms`)                            |
| **TC-04** | Bật **Game Mode**, thử bấm `Alt+Tab` / `Lock`         | Nút bị khóa không thực thi; nút Volume/Mute/`G-Helper Mode` vẫn dùng bình thường                                 |
| **TC-05** | Gửi request giả `POST /api/action` với `{"id": "rm -rf"}`   | Server trả lỗi `400/403` từ chối thực thi                                                            |
| **TC-06** | Tắt màn hình BB Leap, đợi 30 giây, mở Task Manager trên PC | Tiến trình Python RAM `< 40 MB`, CPU về mức `0.0% – 0.1%` (Smart-Idle hoạt động)                |
| **TC-07** | Chơi thử game 10 phút khi BlackBerry Box đang chạy            | Không xuất hiện giật khựng do polling, không văng cửa sổ game                                      |

---

## 7. Cấu hình cần chốt trước khi viết code v1.0

- [ ] **Bố cục mặc định:** Nằm ngang (lưới nút `4×2`) hay Dựng dọc (lưới `2×4`).
- **Lưới nút 3×3 hiện tại (v1.0):**
  - `safe_in_game: true`: `Play/Pause`, `G-Helper Mode` (chuyển xoay vòng `Silent` → `Balanced` → `Turbo` trên ASUS ROG Strix G513IE), `Mute`, `Vol+`, `Vol-`.
  - `safe_in_game: false` (`lockable: true`): `Lock`, `Task Manager`, `Alt+Tab` (chuyển đổi giữa các cửa sổ ứng dụng, tự khóa khi bật Game Mode), `Win+Shift+S`.
- **Ghi chú nút `G-Helper Mode` (`id: "ghelper_mode"`):**
  - Cờ `"safe_in_game": true` để bấm được ngay cả khi đang chơi game mà không bị khóa hay mất focus cửa sổ game.
  - Vì `pyautogui` không gửi trực tiếp phím cứng `Fn`, backend gửi tổ hợp phím mặc định `Ctrl + Shift + Alt + F5` (`"keys": ["ctrl", "shift", "alt", "f5"]` trong `config.json`).
  - Trong **G-Helper → Extra**, gán/map tổ hợp phím `Ctrl + Shift + Alt + F5` cho chức năng chuyển đổi Performance Mode (hoặc sửa lại mảng `"keys"` trong `config.json` theo phím bạn muốn).
- [x] **Danh sách nút ưu tiên v1.0:** Media (`Play/Pause`), `G-Helper Mode`, Volume (`Mute`, `Vol+`, `Vol-`), `Lock`, `Task Manager`, `Alt+Tab`, `Win+Shift+S`.
- [ ] **Bảo vệ & GPU:** Có bật sẵn mã PIN 4 số không? Có tích hợp ô đọc GPU ngay ở v1.0 không?
