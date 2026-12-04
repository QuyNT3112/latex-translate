"""Starter LaTeX templates and sample image generator for new projects."""

from __future__ import annotations

import struct
import zlib


def generate_sample_png(width: int = 360, height: int = 200) -> bytes:
    """Generate a clean sample PNG diagram without external image dependencies."""

    def _chunk(chunk_type: bytes, data: bytes) -> bytes:
        length = struct.pack("!I", len(data))
        crc = struct.pack("!I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
        return length + chunk_type + data + crc

    rows = bytearray()
    for y in range(height):
        rows.append(0)  # filter type 0 (None)
        for x in range(width):
            # Soft slate background with a geometric accent wave and border
            border = x < 4 or x >= width - 4 or y < 4 or y >= height - 4
            if border:
                r, g, b = 19, 138, 88  # Overleaf green border
            else:
                # Subtle grid lines every 30px
                on_grid = (x % 30 == 0) or (y % 30 == 0)
                # Sine-like curve band
                wave_y = int(height * 0.55 - 45 * ((x / width) * 2 - 1) ** 2 + 25 * ((x % 90) / 90.0))
                on_curve = abs(y - wave_y) <= 3
                # Bar chart blocks on the left
                in_bar1 = 45 <= x <= 85 and y >= 110 and y <= 170
                in_bar2 = 100 <= x <= 140 and y >= 80 and y <= 170
                in_bar3 = 155 <= x <= 195 and y >= 55 and y <= 170

                if on_curve:
                    r, g, b = 220, 53, 69
                elif in_bar1:
                    r, g, b = 19, 138, 88
                elif in_bar2:
                    r, g, b = 33, 150, 243
                elif in_bar3:
                    r, g, b = 255, 152, 0
                elif on_grid:
                    r, g, b = 226, 232, 240
                else:
                    r, g, b = 248, 250, 252
            rows.extend((r, g, b))

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(rows), level=6)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", idat)
        + _chunk(b"IEND", b"")
    )


ARTICLE_MAIN_TEX = r"""\documentclass[11pt,a4paper]{article}
\usepackage[utf8]{inputenc}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\usepackage{hyperref}
\usepackage{geometry}
\geometry{margin=2.5cm}

\title{\textbf{PyOverleaf Demo Document}}
\author{Tác giả: PyOverleaf Studio}
\date{\today}

\begin{document}

\maketitle

\begin{abstract}
Đây là tài liệu mẫu được biên dịch trực tiếp từ mã nguồn LaTeX lưu trong cơ sở dữ liệu SQLite.
Bạn có thể chỉnh sửa mã nguồn bên trái, tải ảnh lên thư mục \texttt{images/} và nhấn \textbf{Compile} (hoặc \texttt{Ctrl+S}) để xem PDF cập nhật ngay lập tức.
\end{abstract}

\section{Giới thiệu}
Hệ thống hỗ trợ đầy đủ các gói LaTeX phổ biến như \texttt{amsmath}, \texttt{graphicx}, \texttt{hyperref} và chia tách nhiều file bằng lệnh \verb|\input{...}|.

\input{sections/math.tex}

\section{Chèn hình ảnh từ Project}
Để hiển thị ảnh đã tải lên dự án, sử dụng lệnh \verb|\includegraphics| với đường dẫn tương đối giống hệt Overleaf:

\begin{figure}[htbp]
    \centering
    \includegraphics[width=0.72\textwidth]{images/sample_diagram.png}
    \caption{Hình ảnh minh họa được lưu trực tiếp trong database và liên kết vào PDF.}
    \label{fig:sample}
\end{figure}

Xem Hình~\ref{fig:sample} ở trên để kiểm tra khả năng hiển thị ảnh nhúng.

\end{document}
"""

ARTICLE_MATH_TEX = r"""\section{Công thức Toán học}
Một số công thức mẫu:
\begin{equation}
    E = mc^2, \qquad \int_{-\infty}^{\infty} e^{-x^2}\,dx = \sqrt{\pi}
\end{equation}

Phương trình bậc hai tổng quát $ax^2 + bx + c = 0$ có nghiệm:
\[
    x = \frac{-b \pm \sqrt{b^2 - 4ac}}{2a}
\]
"""

REPORT_MAIN_TEX = r"""\documentclass[12pt,a4paper]{report}
\usepackage[utf8]{inputenc}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\usepackage{geometry}
\geometry{margin=2.5cm}

\title{Báo cáo Kỹ thuật}
\author{PyOverleaf User}
\date{\today}

\begin{document}
\maketitle
\tableofcontents

\chapter{Tổng quan}
Nội dung chương mở đầu. Hãy tải ảnh lên và chèn bằng \verb|\includegraphics[width=0.8\textwidth]{images/ten_anh.png}|.

\chapter{Kết quả}
Viết nội dung kết quả tại đây.

\end{document}
"""

BLANK_MAIN_TEX = r"""\documentclass[11pt,a4paper]{article}
\usepackage[utf8]{inputenc}
\usepackage{graphicx}

\begin{document}

Hello, PyOverleaf!

\end{document}
"""


def get_template_files(template: str) -> list[dict]:
    """Return initial files for the chosen project template."""
    if template == "blank":
        return [
            {
                "path": "main.tex",
                "is_binary": False,
                "content_text": BLANK_MAIN_TEX,
                "mime_type": "text/x-tex",
            }
        ]
    if template == "report":
        return [
            {
                "path": "main.tex",
                "is_binary": False,
                "content_text": REPORT_MAIN_TEX,
                "mime_type": "text/x-tex",
            }
        ]
    # Default: "article"
    return [
        {
            "path": "main.tex",
            "is_binary": False,
            "content_text": ARTICLE_MAIN_TEX,
            "mime_type": "text/x-tex",
        },
        {
            "path": "sections/math.tex",
            "is_binary": False,
            "content_text": ARTICLE_MATH_TEX,
            "mime_type": "text/x-tex",
        },
        {
            "path": "images/sample_diagram.png",
            "is_binary": True,
            "content_blob": generate_sample_png(),
            "mime_type": "image/png",
        },
    ]
