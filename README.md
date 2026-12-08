# HanaFlow Studio — Công cụ Quảng bá Ngách & Chạy CLI

Phiên bản tinh gọn phát triển từ lõi chạy **Claude Code / Codex CLI + Workflow & Skill** của `hanamedia`, thiết kế lại hoàn toàn giao diện theo phong cách tối giản hiện đại (thanh điều hướng ngang trên cùng, hỗ trợ Sáng/Tối), kết hợp **Quảng bá Ngách**, **Xưởng Làm Phim AI 3 cột**, **Tài khoản Muse Chrome kèm Proxy riêng từng nick**, **Tạo Video Hàng Loạt** và **Auto Edit theo video mẫu**.

## Điểm nổi bật

- **Màn hình chính Quảng bá Ngách & Sản phẩm (`Quảng bá`)**:
  - **Hero Spotlight** nổi bật ngay đầu trang với ảnh banner tự chọn (hoặc đồ họa sản phẩm tự vẽ theo màu nhấn), 3 điểm nổi bật, cam kết/chỉ số và nút **Chạy CLI ngách này** 1 chạm.
  - **Tự tùy chỉnh mọi nội dung ngay trong app**: thêm/sửa/xóa ngách, đổi thương hiệu & thanh thông báo, tải ảnh banner, ghim bất kỳ ngách nào lên Hero chính, gắn sẵn Workflow CLI và Prompt mẫu.
  - **Chế độ Trình chiếu (`Trình chiếu`)**: ẩn toàn bộ nút chỉnh sửa để quay video giới thiệu hoặc demo quảng bá sản phẩm cho khách hàng đẹp và chuyên nghiệp nhất.
- **Xưởng Làm Phim AI (`Xưởng Phim` & `cli.py film`)**:
  - Giao diện danh sách dự án bên trái + lưới **Storyboard 3 cột trực quan** hiển thị ảnh khung hình thật trích từ video MP4, mốc thời gian `0:00.0 · 5.5s`, nhãn khóa nhân vật, lời dẫn tiếng Việt, hộp **Image Prompt** và **Video Motion Prompt**.
  - Kiến trúc Multi-Agent (`film-studio` workflow) kết hợp tinh hoa từ các xưởng làm phim mã nguồn mở nhiều sao nhất GitHub theo ngôn ngữ: `harry0703/MoneyPrinterTurbo` (Python · 148k★), `HBAI-Ltd/Toonflow-app` (TypeScript · 23.9k★), `nexu-io/openmotion` (19.1k★), `chatfire-AI/huobao-drama` (18.3k★), `zenstory-ai/drama-skills` (CLI Skills MIT · 5.5k★) và `xuanyustudio/LocalMiniDrama` (JS · 2.6k★).
  - Hỗ trợ **Nhập file SRT / JSON**, **Tạo phim bằng Claude Code / Codex CLI**, **Tạo clip hàng loạt** (FFmpeg nhanh hoặc **Muse Chrome + Proxy**), **Ghép thành phim** và cài nhanh gói `drama-skills` ngay trong nút **★ Kho GitHub**.
- **Tài khoản Muse Chrome & Proxy riêng cho từng nick (`Muse Proxy` & `cli.py muse`)**:
  - **1 tài khoản = 1 hồ sơ Chrome độc lập + 1 Proxy riêng** (`IP:port:user:pass`, `http://user:pass@host:port`, `http://host:port`, `https://host:port`, `socks5://host:port`).
  - Cầu nối **ProxyBridge cục bộ** tự chèn `Proxy-Authorization` cho HTTP proxy có mật khẩu — không bật popup đòi mật khẩu trên Chrome và không lộ mật khẩu ra log/JSON công khai.
  - Hỗ trợ thêm lẻ, **nhập hàng loạt** (`email|IP:port:user:pass|mailbox`), **gán Proxy 1-1 hàng loạt**, **Test Proxy (ms)**, **Đăng nhập Chrome** và **Check phiên LIVE**.
- **Tạo Video Hàng Loạt (`Tạo Video` & `cli.py video`)**:
  - Nhập 1–200 prompt cùng lúc (dán trực tiếp, nhập `.txt`/`.json` hoặc lấy thẳng từ kết quả CLI).
  - Hỗ trợ 3 bộ máy: **Muse AI (Chrome · chạy nhiều tài khoản song song với Proxy riêng & tự chuyển nick khi hết hạn mức)**, **FFmpeg Promo nhanh** (offline, miễn phí, tích hợp sẵn FFmpeg trong `.exe`) và **Google Veo 3 API** (`Veo 3.1 Fast` / `Quality`).
  - Ghép toàn bộ cảnh đã xong thành 1 file MP4 hoàn chỉnh và chuyển thẳng sang **Auto Edit**.
- **Tự Động Edit Video Theo Video Mẫu (`Auto Edit` & `cli.py edit`)**:
  - Tự đo thông số & dò điểm cắt cảnh của video mẫu thành `edit_blueprint.json` + trích ảnh khung mẫu (`sample_frames/`).
  - Chạy **workflow `auto-edit` bằng Claude Code hoặc Codex CLI** để AI tự chọn đoạn đẹp từ kho clip thô và chạy FFmpeg dựng thành phẩm, hoặc bấm **Dựng nhanh đúng nhịp (FFmpeg)** ngay lập tức.
- **Chạy được cả App Desktop lẫn dòng lệnh CLI thuần**:
  - **App Desktop (PySide6)**: thanh điều hướng ngang phẳng hiện đại (`Quảng bá` · `Xưởng Phim` · `Tạo Video` · `Muse Proxy` · `Auto Edit` · `Chạy CLI` · `Workflow` · `Cài đặt`), chuyển **Sáng / Tối** tức thì.
  - **Dòng lệnh CLI (`cli.py` / `hanaflow-cli.exe`)**: đầy đủ lệnh `status`, `niches`, `film`, `muse`, `video`, `edit`, `workflows`, `run`, `outputs`, `update`.
- **Tương thích Workflow & Skill với HanaMedia**:
  - Quản lý `workflows/<slug>/skills/<name>/SKILL.md`, nhập kỹ năng từ thư mục hoặc `.zip` có kiểm tra an toàn, đồng bộ có bảo vệ xung đột sang `.claude/skills`, `.agents/skills` và `~/.codex/skills`.
  - Hỗ trợ cả **Claude Code CLI (`claude`)** và **Codex CLI (`codex`)**, đọc stream JSON và dịch nhật ký tiếng Việt trực tiếp.

## Cài đặt nhanh

### Trên Windows (Bộ cài `.exe` & Tự cập nhật)
1. **Cách nhanh nhất (không cần cài Python)**: vào mục **Releases** (hoặc tab **Actions → Windows app**) của repo `Payne2003/tool` để tải `HanaFlow-Setup-<version>.exe` (cài tự động, tạo shortcut Desktop) hoặc `HanaFlow-Portable-<version>.zip` (gồm cả `HanaFlow.exe` và `hanaflow-cli.exe`).
2. **Tự cập nhật trong app**: mỗi lần đẩy code lên `main`, GitHub Actions tự build bộ cài `.exe` mới kèm mã SHA-256 và đăng lên **Releases**. App đã cài sẽ tự hiện banner **Có bản cập nhật mới → Cập nhật ngay**, tải và cài đè mà **giữ nguyên toàn bộ dữ liệu & ngách quảng bá** ở `%LOCALAPPDATA%\HanaFlow\data`.
3. **Chạy hoặc tự đóng gói từ mã nguồn**:
   - Cài Python 3.11+ (chọn **Add Python to PATH**).
   - Chạy `CAI_DAT_WINDOWS.cmd` một lần → mở app bằng `CHAY_APP.cmd` hoặc chạy CLI bằng `CHAY_CLI.cmd`.
   - Tự đóng gói `.exe`: chạy `DONG_GOI_WINDOWS.cmd` → nhận kết quả tại `dist\HanaFlow\HanaFlow.exe`, `dist\HanaFlow\hanaflow-cli.exe` và `dist\HanaFlow-Setup-<version>.exe` (nếu có Inno Setup 6).

### Trên Linux / macOS
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

## Sử dụng qua dòng lệnh CLI (`cli.py`)

```bash
# Kiểm tra trạng thái Claude Code / Codex CLI và môi trường
python cli.py status

# Xem danh sách các ngách quảng bá đang hiển thị trên giao diện chính
python cli.py niches list

# Thêm một ngách quảng bá mới và đưa thẳng lên Hero chính
python cli.py niches add \
  --name "Review Mỹ Phẩm AI" \
  --headline "Ra kịch bản review 9:16 chốt đơn trong 60 giây" \
  --highlights "3 Hook giữ chân|Prompt cảnh cận sản phẩm|Chạy 1 lệnh CLI" \
  --workflow product-promo \
  --featured

# Xem trước lệnh & prompt sẽ gửi cho CLI (không chạy thật)
python cli.py run ugc-san-pham --dry-run

# Chạy trực tiếp ngách quảng bá hoặc workflow bằng Claude Code / Codex CLI
python cli.py run ugc-san-pham --engine auto
python cli.py run product-promo --engine claude --topic "Bình giữ nhiệt thông minh hiển thị nhiệt độ"
python cli.py run wildlife --video /duong-dan/video-mau.mp4

# Đồng bộ bộ kỹ năng sang .claude/skills & Codex
python cli.py workflows sync

# Xem danh sách kết quả đã tạo trong thư mục output/
python cli.py outputs
```

## Kiểm thử tự động

```bash
python -m unittest discover -s tests -v
```
