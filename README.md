# PyOverleaf

Trình soạn thảo LaTeX và biên dịch PDF trực tiếp chạy cục bộ (phong cách Overleaf), hỗ trợ chạy dưới dạng web app hoặc **mini-app desktop (`.exe`)** trên Windows.

## Công nghệ sử dụng

- **Backend**: Python 3.13+, [FastAPI](https://fastapi.tiangolo.com/), [Uvicorn](https://www.uvicorn.org/), [SQLAlchemy](https://www.sqlalchemy.org/)
- **Cơ sở dữ liệu**: SQLite (`pyoverleaf.db`) — lưu trữ toàn bộ dự án, mã nguồn `.tex`, ảnh nhị phân (BLOB), log biên dịch và file PDF gần nhất
- **Frontend**: HTML5, CSS3, JavaScript thuần, [Ace Editor](https://ace.c9.io/) (tô màu cú pháp LaTeX, giao diện Sáng / Tối)
- **Trình biên dịch LaTeX**: [Tectonic](https://tectonic-typesetting.github.io/) (tự động tải gói TeX khi cần), đồng thời hỗ trợ `pdflatex`, `xelatex`, `lualatex` nếu đã cài trên máy
- **Desktop Mini-App & Đóng gói**: [pywebview](https://pywebview.flowrl.com/) (cửa sổ Edge WebView2) + [PyInstaller](https://pyinstaller.org/)

## Chức năng chính

- **Quản lý nhiều dự án**: màn hình tổng quan hỗ trợ tìm kiếm, tạo dự án mới (từ mẫu có sẵn hoặc trống), đổi tên, xóa, xuất toàn bộ dự án ra `.zip` hoặc tải PDF.
- **Import dự án từ `.zip`**: tự động giải nén, bỏ qua file rác/file trung gian (`.aux`, `.log`, `__MACOSX`, ...), giữ nguyên ảnh và tự nhận diện file `.tex` chính.
- **Soạn thảo LaTeX 3 cột trực quan**:
  - Cột trái: cây thư mục dự án, tạo/đổi tên/xóa file, kéo-thả tải ảnh lên `images/` và chèn nhanh `\includegraphics{...}`.
  - Cột giữa: Ace Editor tô màu cú pháp LaTeX, hỗ trợ phím tắt `Ctrl+S` / `Ctrl+Enter` và đổi theme Sáng / Tối.
  - Cột phải: xem trước PDF trực tiếp kèm danh sách lỗi/cảnh báo và log biên dịch chi tiết.
- **Biên dịch tốc độ cao**: build cache tăng dần theo từng dự án + chế độ **Fast Mode** (1-pass), tùy chọn **Auto-compile** khi ngừng gõ, tự động fallback tải gói TeX nếu chưa có trong cache cục bộ.
- **Chạy dạng Mini-App độc lập (`.exe`)**: mở trực tiếp như ứng dụng desktop riêng biệt (không cần mở terminal hay trình duyệt thủ công), tự động tắt backend khi đóng cửa sổ.

## Cài đặt & Chạy từ mã nguồn (Windows)

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
powershell -ExecutionPolicy Bypass -File .\scripts\setup_tectonic.ps1
```

> Lần biên dịch đầu tiên Tectonic sẽ tải các gói TeX cần thiết về cache (mất khoảng 1–2 phút), các lần sau chỉ mất dưới 1 giây.

Chạy web server:

```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

Mở http://127.0.0.1:8000 (hoặc chạy `.\.venv\Scripts\python.exe launcher.py` để mở dạng mini-app).

## Đóng gói thành file `.exe` Mini-App

```powershell
.\.venv\Scripts\pyinstaller.exe --noconfirm --clean PyOverleaf.spec
```

File thực thi sau khi build nằm tại `dist\PyOverleaf.exe` (đã đóng gói sẵn backend, frontend, icon `assets\pyoverleaf.ico` và `bin\tectonic.exe`).

## Kiểm thử

```powershell
.\.venv\Scripts\pytest.exe -v
```
