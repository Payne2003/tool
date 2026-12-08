"""Các bộ Workflow & SKILL.md mặc định đi kèm HanaFlow (chạy ngay với Claude Code / Codex CLI)."""

BUILTINS = {
    "product-promo": {
        "name": "Quảng Bá Sản Phẩm & UGC",
        "builtin": True,
        "command": "Chạy quy trình hanaflow-product-promo để tạo gói quảng bá sản phẩm & prompt video ngắn",
        "description": "Phân tích điểm mạnh sản phẩm (USP), viết 3 hook 3 giây đầu, kịch bản 9:16 và xuất bộ prompt tiếng Anh từng cảnh.",
        "agents": {
            "conductor": {"name": "Master Agent", "role": "Điều phối quảng bá", "skill": "hanaflow-product-promo"},
            "analyst": {"name": "USP Analyst", "role": "Phân tích sản phẩm & Hook", "skill": "hanaflow-product-promo"},
            "writer": {"name": "Prompt Writer", "role": "Viết prompt cảnh quay", "skill": "hanaflow-product-promo"},
        },
        "skills": {
            "hanaflow-product-promo/SKILL.md": """---
name: hanaflow-product-promo
description: Tạo trọn bộ gói quảng bá sản phẩm mới gồm 3 Hook mở đầu, kịch bản 9:16, lời thoại bán hàng tự nhiên và prompt video tiếng Anh từng cảnh.
---

# HanaFlow Product Promo Workflow

Khi được yêu cầu tạo gói quảng bá cho sản phẩm hoặc ngách mới:

1. **Phân tích sản phẩm & chân dung người mua**:
   - Xác định 1 nỗi đau lớn nhất (Pain Point) và 3 điểm khác biệt rõ ràng (USP).
   - Viết 3 biến thể **Hook 3 giây đầu** (tò mò, so sánh trước/sau, kết quả trực diện).

2. **Dựng kịch bản video ngắn (30–45 giây, 9:16)**:
   - Chia thành 5–7 cảnh liền mạch, mỗi cảnh 5–8 giây.
   - Mỗi cảnh gồm: thời lượng, góc quay, hành động sản phẩm/người dùng, lời thoại ngắn gọn tiếng Việt và chữ phủ màn hình (text overlay).

3. **Xuất bộ prompt video tiếng Anh**:
   - Viết mỗi cảnh thành 1 prompt tiếng Anh rõ ánh sáng, bối cảnh, chuyển động máy quay, không chứa text/watermark trên khung hình.
   - Ghi 2 file kết quả trong `output/<ten-du-an>/`:
     - `promo_plan_<ten-du-an>.md`: toàn bộ Hook, kịch bản tiếng Việt, gợi ý CTA.
     - `hanaflow_<ten-du-an>.json`: danh sách `scenes` chuẩn gồm `scene`, `duration`, `voiceover_vi`, `prompt`.
""",
        },
    },
    "short-story": {
        "name": "Kịch Bản Faceless & Shorts",
        "builtin": True,
        "command": "Chạy quy trình hanaflow-short-story để viết kịch bản kênh Faceless & prompt minh họa",
        "description": "Viết kịch bản kể chuyện / kiến thức ngắn giữ chân người xem, tách nhịp hồi và xuất prompt minh họa từng cảnh.",
        "agents": {
            "conductor": {"name": "Master Agent", "role": "Điều phối kịch bản", "skill": "hanaflow-short-story"},
            "analyst": {"name": "Story Architect", "role": "Chia nhịp hồi & cao trào", "skill": "hanaflow-short-story"},
            "writer": {"name": "Visual Prompt Writer", "role": "Viết prompt hình ảnh", "skill": "hanaflow-short-story"},
        },
        "skills": {
            "hanaflow-short-story/SKILL.md": """---
name: hanaflow-short-story
description: Viết kịch bản video ngắn dạng Faceless / kể chuyện chia theo nhịp hồi, kèm lời thoại tiếng Việt và prompt hình ảnh tiếng Anh.
---

# HanaFlow Short Story Workflow

1. **Xây cấu trúc giữ chân người xem**:
   - Hồi 1 (0–5s): Câu mở đầu tạo tò mò hoặc nghịch lý.
   - Hồi 2 (5–30s): Diễn biến nhanh, mỗi 5–6 giây đổi một hình ảnh mới.
   - Hồi 3 (30–45s): Đúc kết giá trị + CTA mềm dẫn về kênh / sản phẩm.

2. **Xuất kết quả trong `output/<ten-du-an>/`**:
   - `script_<ten-du-an>.md`: kịch bản hoàn chỉnh theo từng cảnh.
   - `hanaflow_<ten-du-an>.json`: mảng `scenes` với `scene`, `duration`, `narration_vi`, `prompt`.
""",
        },
    },
    "wildlife": {
        "name": "Động Vật Hoang Dã (HanaMedia)",
        "builtin": True,
        "command": "Chạy hanamedia-wildlife-workflow",
        "description": "Workflow tương thích HanaMedia: phân tích video gốc trong input/ hoặc viết mới theo chủ đề, xuất prompt 8–10 giây chuẩn điện ảnh.",
        "agents": {
            "conductor": {"name": "Master Agent", "role": "Điều phối Wildlife", "skill": "hanamedia-wildlife-workflow"},
            "analyst": {"name": "Agent Phân tích", "role": "Phân tích cảnh & chuyển động", "skill": "hanamedia-wildlife-workflow"},
            "writer": {"name": "Agent Viết prompt", "role": "Viết prompt 8–10s", "skill": "hanamedia-wildlife-workflow"},
        },
        "skills": {
            "hanamedia-wildlife-workflow/SKILL.md": """---
name: hanamedia-wildlife-workflow
description: Phân tích video tham khảo trong input/ hoặc chủ đề mới, xuất chuỗi prompt điện ảnh 8-10 giây và JSON tương thích HanaMedia.
---

# HanaMedia Compatible Wildlife Workflow

1. Nếu có video trong `input/`, phân tích nhịp chuyển động và các điểm cắt cảnh (`*_cuts.txt` nếu có). Nếu người dùng cung cấp chủ đề trực tiếp, xây cốt truyện 5–8 cảnh liền mạch.
2. Mỗi cảnh dài 8–10 giây, mô tả rõ: bối cảnh thiên nhiên, ánh sáng, chuyển động máy quay, hành vi động vật tự nhiên (không nhân hóa, không chữ/logo).
3. Xuất kết quả vào `output/<ten-du-an>/`:
   - `Wildlife_Prompts_EN_<ten-du-an>.txt`: mỗi dòng 1 prompt tiếng Anh.
   - `hanamedia_<ten-du-an>.json`: gồm `"character"` và mảng `"scenes"` (`scene`, `duration`, `prompt`).
""",
        },
    },
    "auto-edit": {
        "name": "Tự Động Edit Theo Video Mẫu",
        "builtin": True,
        "command": "Chạy quy trình hanaflow-auto-edit để phân tích video mẫu và dựng video bằng FFmpeg",
        "description": "Đọc nhịp cắt cảnh & khung hình video mẫu trong edit_blueprint.json, chọn đoạn đẹp từ kho clip thô và tự chạy FFmpeg xuất video thành phẩm.",
        "agents": {
            "conductor": {"name": "Master Editor", "role": "Điều phối nhịp dựng", "skill": "hanaflow-auto-edit"},
            "analyst": {"name": "Style Analyst", "role": "Phân tích video mẫu", "skill": "hanaflow-auto-edit"},
            "writer": {"name": "FFmpeg Builder", "role": "Cắt ghép & xuất MP4", "skill": "hanaflow-auto-edit"},
        },
        "skills": {
            "hanaflow-auto-edit/SKILL.md": """---
name: hanaflow-auto-edit
description: Tự động edit video từ kho clip thô bám sát nhịp cắt cảnh, tiết tấu và bố cục của video mẫu bằng FFmpeg.
---

# HanaFlow Auto-Edit Workflow (Claude Code / Codex)

Khi được giao dự án tự động edit video theo video mẫu:

1. **Đọc Blueprint & quan sát video mẫu**:
   - Đọc file `auto-edit/<project>/edit_blueprint.json` để nắm rõ:
     - Danh sách `shots` (mốc `start`, `end`, `duration` của từng cảnh trong video mẫu).
     - Tốc độ cắt (`avg_shot_seconds`, `cuts_per_minute`), tỷ lệ khung hình đích (`target_aspect`).
     - Danh sách `raw_clips` kèm đường dẫn và thời lượng từng clip thô.
   - Xem ảnh trong `auto-edit/<project>/sample_frames/` để nhận biết phong cách khung hình, bố cục, độ sáng, góc máy của video mẫu.

2. **Lập kế hoạch cắt ghép thông minh**:
   - Ghép từng shot của video mẫu với đoạn nội dung phù hợp nhất từ `raw_clips` (tránh lặp trùng cùng 1 giây đầu nếu clip dài; ưu tiên chuyển động rõ nét).
   - Giữ đúng tổng nhịp dựng, tỷ lệ khung hình (`scale + crop + setsar=1, fps=30, format=yuv420p`), cân bằng âm lượng hoặc ghép audio liền mạch.
   - Áp dụng thêm yêu cầu dựng của người dùng (zoom nhẹ, fade chuyển cảnh, text/nhạc nếu có sẵn).

3. **Chạy FFmpeg & kiểm tra thành phẩm**:
   - Dùng `ffmpeg` có sẵn trong `PATH` (hoặc biến môi trường `HANAFLOW_FFMPEG`) để cắt từng đoạn, chuẩn hóa và ghép thành 1 file MP4 duy nhất tại `output_rel` (thường là `output/auto-edit/<project>/final_edited.mp4`).
   - Kiểm tra file MP4 tồn tại, dung lượng > 10KB và đọc được bằng `ffmpeg -i`.
   - Ghi báo cáo `edit_plan.md` cùng thư mục đầu ra (ghi rõ từng shot lấy từ clip nào, giây nào, và lệnh FFmpeg đã chạy).
""",
        },
    },
}
