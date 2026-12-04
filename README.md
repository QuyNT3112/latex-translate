# PyOverleaf

Trình soạn thảo LaTeX và biên dịch PDF trực tiếp bằng Python (FastAPI + SQLite + Tectonic), giao diện giống Overleaf.

## Tính năng
- **Màn hình chính quản lý nhiều dự án**: tìm kiếm, tạo mới, đổi tên, xóa, tải PDF / ZIP.
- **Import dự án từ file `.zip`** (kèm ảnh, tự nhận diện file chính, bỏ qua file rác).
- **Soạn thảo LaTeX 3 cột**: cây thư mục | Ace Editor có tô màu cú pháp | xem trước PDF.
- **Tải ảnh lên** (kéo-thả) vào `images/` và chèn nhanh `\includegraphics{...}`.
- **Biên dịch nhanh**: build cache tăng dần + Fast Mode 1-pass (~0.4s), tùy chọn Auto-compile; phím tắt `Ctrl+S` / `Ctrl+Enter`.
- **Lưu toàn bộ vào SQLite** (`pyoverleaf.db`): mã nguồn, ảnh (BLOB), log và PDF gần nhất.
- Hỗ trợ `tectonic`, `pdflatex`, `xelatex`, `lualatex` (nếu đã cài).

## Cài đặt (Windows)

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
powershell -ExecutionPolicy Bypass -File .\scripts\setup_tectonic.ps1
```

> Lần biên dịch đầu tiên Tectonic sẽ tải các gói TeX cần thiết về cache (mất khoảng 1–2 phút), các lần sau chỉ mất dưới 1 giây.

## Chạy

```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

Mở http://127.0.0.1:8000

## Kiểm thử

```powershell
.\.venv\Scripts\pytest.exe -v
```
