"""Quản lý nội dung quảng bá sản phẩm & ngách mới hiển thị ngay trên giao diện chính.

Dữ liệu lưu trong data/showcase.json (ảnh banner chép vào data/banners/).
Mỗi ngách quảng bá có thể gắn trực tiếp với một Workflow CLI để bấm là chạy thử ngay.
"""
import json
import os
import re
import shutil
import threading
import time
import unicodedata
from pathlib import Path

from .paths import data_root

ACCENTS = {
    "emerald": {"name": "Ngọc lục bảo", "hex": "#0D9488", "soft": "#CCFBF1", "dark": "#134E4A"},
    "amber": {"name": "Hổ phách", "hex": "#D97706", "soft": "#FEF3C7", "dark": "#78350F"},
    "sky": {"name": "Xanh bầu trời", "hex": "#0284C7", "soft": "#E0F2FE", "dark": "#0C4A6E"},
    "rose": {"name": "Đỏ san hô", "hex": "#E11D48", "soft": "#FFE4E6", "dark": "#881337"},
    "indigo": {"name": "Chàm hiện đại", "hex": "#4F46E5", "soft": "#E0E7FF", "dark": "#312E81"},
    "slate": {"name": "Than sang trọng", "hex": "#334155", "soft": "#E2E8F0", "dark": "#0F172A"},
}

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

DEFAULT_BRAND = {
    "name": "HanaFlow",
    "subtitle": "AI NICHE STUDIO & CLI",
    "announcement": "Bản rút gọn chuyên quảng bá ngách mới · Tích hợp Claude Code & Codex CLI",
    "promo_contact": "Liên hệ hợp tác & nhận bộ Workflow mẫu",
    "promo_url": "",
}

DEFAULT_NICHES = [
    {
        "id": "ugc-san-pham",
        "name": "Quảng Bá Sản Phẩm & Review UGC",
        "badge": "NGÁCH MỚI · NỔI BẬT",
        "category": "Thương mại điện tử",
        "headline": "Biến ý tưởng sản phẩm thành kịch bản & prompt video chốt đơn chỉ với 1 lệnh CLI",
        "description": (
            "Quy trình tự động phân tích USP sản phẩm, tạo hook 3 giây đầu giữ chân người xem và xuất trọn bộ "
            "prompt dựng video ngắn 9:16 cho TikTok, Reels, Shorts."
        ),
        "highlights": [
            "Tạo 3 biến thể Hook bán hàng mở đầu trong 30 giây",
            "Xuất kịch bản phân cảnh + prompt tiếng Anh chuẩn từng shot 5–8s",
            "Chạy trực tiếp qua Claude Code hoặc Codex CLI ngay trên máy",
        ],
        "metric": "Tăng 3x tốc độ ra mắt video test sản phẩm",
        "cta": "Chạy CLI ngách này",
        "accent": "emerald",
        "image_path": "",
        "workflow_slug": "product-promo",
        "sample_prompt": (
            "Sản phẩm: Máy pha cà phê mini cầm tay cho dân văn phòng & du lịch. "
            "Mục tiêu: Video quảng cáo 30 giây tỷ lệ 9:16 nhấn mạnh sự tiện lợi, pha espresso đậm vị trong 45 giây, "
            "có 3 hook mở đầu thu hút và prompt từng cảnh chi tiết."
        ),
        "featured": True,
        "order": 1,
    },
    {
        "id": "wildlife-cinematic",
        "name": "AI Wildlife & Kể Chuyện Điện Ảnh",
        "badge": "NGÁCH VIRAL SHORTS",
        "category": "Kênh nội dung AI",
        "headline": "Xây kênh video động vật hoang dã chuẩn điện ảnh — giữ liền mạch từng chuyển động",
        "description": (
            "Tương thích hoàn toàn với workflow Wildlife từ HanaMedia: phân tích video tham khảo hoặc viết mới "
            "theo cốt truyện giàu cảm xúc, tối ưu chuyển động camera & ánh sáng."
        ),
        "highlights": [
            "Phân tích điểm cắt cảnh & hành vi nhân vật tự động",
            "Prompt chuẩn khung 8–10 giây, hạn chế lỗi biến dạng AI",
            "Hỗ trợ gửi video mẫu hoặc chỉ cần nhập ý tưởng cốt truyện",
        ],
        "metric": "Tương thích 100% kỹ năng HanaMedia",
        "cta": "Thử Workflow Wildlife",
        "accent": "amber",
        "image_path": "",
        "workflow_slug": "wildlife",
        "sample_prompt": (
            "Chủ đề: Chú báo tuyết con lần đầu học săn mồi trên sườn núi băng lúc bình minh, "
            "ánh nắng vàng xuyên qua sương mù, 5 cảnh liền mạch 8 giây, phong cách National Geographic 4K."
        ),
        "featured": False,
        "order": 2,
    },
    {
        "id": "faceless-story",
        "name": "Kênh Faceless & Kiến Thức Nhanh",
        "badge": "CHUYỂN ĐỔI CAO",
        "category": "Giáo dục & Thương hiệu",
        "headline": "Sản xuất hàng loạt kịch bản kể chuyện không lộ mặt cho YouTube Shorts & TikTok",
        "description": (
            "Đóng gói sẵn cấu trúc mở đầu tò mò – cao trào – kêu gọi hành động (CTA), giúp xây hệ thống kênh "
            "bền vững và dẫn traffic về sản phẩm chủ lực."
        ),
        "highlights": [
            "Tự chia nhịp hồi kịch bản chuẩn giữ chân người xem trên 65%",
            "Kèm gợi ý lời thoại tự nhiên và góc máy minh họa cho từng đoạn",
            "Lưu thành JSON & TXT gọn gàng trong thư mục output/",
        ],
        "metric": "Triển khai đều đặn 10+ kịch bản mỗi ngày",
        "cta": "Tạo kịch bản ngay",
        "accent": "sky",
        "image_path": "",
        "workflow_slug": "short-story",
        "sample_prompt": (
            "Ngách: Mẹo tối ưu góc làm việc tối giản cho người làm việc tại nhà. "
            "Viết kịch bản faceless 45 giây gồm lời thoại tiếng Việt tự nhiên + prompt hình ảnh minh họa tiếng Anh từng cảnh."
        ),
        "featured": False,
        "order": 3,
    },
    {
        "id": "affiliate-tech",
        "name": "Affiliate Công Nghệ & Đồ Gia Dụng",
        "badge": "TEST NGÁCH NHANH",
        "category": "Affiliate Marketing",
        "headline": "Lên dàn ý review sản phẩm công nghệ & so sánh trực quan để test win nhanh",
        "description": (
            "Tập trung vào nỗi đau khách hàng, so sánh trước – sau khi dùng sản phẩm và kết thúc bằng CTA "
            "tự nhiên gắn giỏ hàng Shopee / TikTok Shop."
        ),
        "highlights": [
            "Cấu trúc PAS (Vấn đề – Khuếch đại – Giải pháp) tối ưu chuyển đổi",
            "Gợi ý góc quay cận cảnh chi tiết sản phẩm & text overlay",
            "Tùy chỉnh prompt & skill ngay trong tab Workflow & Skill",
        ],
        "metric": "Rút ngắn 80% thời gian lên kịch bản test",
        "cta": "Chạy mẫu Affiliate",
        "accent": "rose",
        "image_path": "",
        "workflow_slug": "product-promo",
        "sample_prompt": (
            "Sản phẩm: Đèn màn hình chống chói cảm ứng không dây giá dưới 500k. "
            "Tạo kịch bản review Affiliate 30 giây dạng trước/sau cho dân lập trình & thiết kế, kèm prompt cảnh quay cận cảnh."
        ),
        "featured": False,
        "order": 4,
    },
]


def slugify_id(text: str) -> str:
    text = str(text or "").replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:48] or f"niche-{int(time.time())}"


def _clean_text(value, limit: int = 500) -> str:
    return re.sub(r"[\x00-\x08\x0b-\x1f]", "", str(value or "")).strip()[:limit]


class ShowcaseStore:
    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root else data_root()
        self.path = self.root / "showcase.json"
        self.banners_dir = self.root / "banners"
        self._lock = threading.Lock()

    def _default_data(self) -> dict:
        return {
            "brand": dict(DEFAULT_BRAND),
            "niches": [dict(item, highlights=list(item["highlights"])) for item in DEFAULT_NICHES],
        }

    def _normalize(self, raw: dict) -> dict:
        brand = dict(DEFAULT_BRAND)
        if isinstance(raw.get("brand"), dict):
            for key in DEFAULT_BRAND:
                if key in raw["brand"]:
                    brand[key] = _clean_text(raw["brand"][key], 200)
        niches = []
        seen = set()
        for idx, item in enumerate(raw.get("niches") or [], start=1):
            if not isinstance(item, dict):
                continue
            nid = slugify_id(item.get("id") or item.get("name") or f"niche-{idx}")
            if nid in seen:
                nid = f"{nid}-{idx}"
            seen.add(nid)
            accent = item.get("accent") if item.get("accent") in ACCENTS else "emerald"
            highlights = [
                _clean_text(h, 160)
                for h in (item.get("highlights") or [])
                if _clean_text(h, 160)
            ][:5]
            niches.append(
                {
                    "id": nid,
                    "name": _clean_text(item.get("name"), 90) or "Ngách mới",
                    "badge": _clean_text(item.get("badge"), 40) or "NGÁCH MỚI",
                    "category": _clean_text(item.get("category"), 40) or "Sản phẩm",
                    "headline": _clean_text(item.get("headline"), 180) or _clean_text(item.get("name"), 90),
                    "description": _clean_text(item.get("description"), 600),
                    "highlights": highlights,
                    "metric": _clean_text(item.get("metric"), 90),
                    "cta": _clean_text(item.get("cta"), 40) or "Chạy CLI ngay",
                    "accent": accent,
                    "image_path": _clean_text(item.get("image_path"), 400),
                    "workflow_slug": _clean_text(item.get("workflow_slug"), 60) or "product-promo",
                    "sample_prompt": _clean_text(item.get("sample_prompt"), 2000),
                    "featured": bool(item.get("featured")),
                    "order": int(item.get("order") or idx),
                }
            )
        if niches and not any(n["featured"] for n in niches):
            niches[0]["featured"] = True
        niches.sort(key=lambda n: (not n["featured"], n["order"], n["name"].lower()))
        return {"brand": brand, "niches": niches}

    def load(self) -> dict:
        with self._lock:
            if not self.path.is_file():
                data = self._default_data()
                self._write_locked(data)
                return data
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    raw = self._default_data()
            except (OSError, ValueError):
                raw = self._default_data()
            return self._normalize(raw)

    def _write_locked(self, data: dict):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def brand(self) -> dict:
        return self.load()["brand"]

    def save_brand(self, updates: dict) -> dict:
        with self._lock:
            data = self._read_raw_locked()
            brand = dict(data["brand"])
            for key in DEFAULT_BRAND:
                if key in (updates or {}):
                    brand[key] = _clean_text(updates[key], 200)
            data["brand"] = brand
            norm = self._normalize(data)
            self._write_locked(norm)
            return norm["brand"]

    def _read_raw_locked(self) -> dict:
        if not self.path.is_file():
            return self._default_data()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return self._normalize(raw) if isinstance(raw, dict) else self._default_data()
        except (OSError, ValueError):
            return self._default_data()

    def list_niches(self) -> list[dict]:
        return self.load()["niches"]

    def featured_niche(self) -> dict | None:
        niches = self.list_niches()
        for item in niches:
            if item.get("featured"):
                return item
        return niches[0] if niches else None

    def get_niche(self, niche_id: str) -> dict | None:
        key = str(niche_id or "").strip().lower()
        for item in self.list_niches():
            if item["id"].lower() == key:
                return item
        return None

    def save_niche(self, payload: dict) -> dict:
        name = _clean_text(payload.get("name"), 90)
        if not name:
            raise ValueError("Vui lòng nhập tên ngách / sản phẩm.")
        with self._lock:
            data = self._read_raw_locked()
            niches = list(data["niches"])
            nid = _clean_text(payload.get("id"), 60)
            existing_idx = next((i for i, n in enumerate(niches) if n["id"] == nid), None) if nid else None
            if existing_idx is None:
                base = slugify_id(nid or name)
                candidate, seq = base, 2
                used = {n["id"] for n in niches}
                while candidate in used:
                    candidate, seq = f"{base}-{seq}", seq + 1
                nid = candidate
                order = max((n["order"] for n in niches), default=0) + 1
            else:
                order = niches[existing_idx]["order"]

            highlights = payload.get("highlights")
            if isinstance(highlights, str):
                highlights = [line.strip("•- \t") for line in highlights.splitlines() if line.strip()]
            elif not isinstance(highlights, list):
                highlights = []

            featured = bool(payload.get("featured"))
            if featured:
                for n in niches:
                    n["featured"] = False

            record = {
                "id": nid,
                "name": name,
                "badge": _clean_text(payload.get("badge"), 40) or "NGÁCH MỚI",
                "category": _clean_text(payload.get("category"), 40) or "Sản phẩm",
                "headline": _clean_text(payload.get("headline"), 180) or name,
                "description": _clean_text(payload.get("description"), 600),
                "highlights": [_clean_text(h, 160) for h in highlights if _clean_text(h, 160)][:5],
                "metric": _clean_text(payload.get("metric"), 90),
                "cta": _clean_text(payload.get("cta"), 40) or "Chạy CLI ngay",
                "accent": payload.get("accent") if payload.get("accent") in ACCENTS else "emerald",
                "image_path": _clean_text(payload.get("image_path"), 400),
                "workflow_slug": _clean_text(payload.get("workflow_slug"), 60) or "product-promo",
                "sample_prompt": _clean_text(payload.get("sample_prompt"), 2000),
                "featured": featured,
                "order": int(payload.get("order") or order),
            }
            if existing_idx is None:
                niches.append(record)
            else:
                niches[existing_idx] = record
            data["niches"] = niches
            norm = self._normalize(data)
            self._write_locked(norm)
            return next(n for n in norm["niches"] if n["id"] == nid)

    def set_featured(self, niche_id: str) -> dict:
        with self._lock:
            data = self._read_raw_locked()
            found = None
            for n in data["niches"]:
                is_target = n["id"] == niche_id
                n["featured"] = is_target
                if is_target:
                    found = n
            if not found:
                raise ValueError(f"Không tìm thấy ngách «{niche_id}».")
            norm = self._normalize(data)
            self._write_locked(norm)
            return next(n for n in norm["niches"] if n["id"] == niche_id)

    def delete_niche(self, niche_id: str) -> bool:
        with self._lock:
            data = self._read_raw_locked()
            before = len(data["niches"])
            data["niches"] = [n for n in data["niches"] if n["id"] != niche_id]
            if len(data["niches"]) == before:
                return False
            norm = self._normalize(data)
            self._write_locked(norm)
            return True

    def import_banner_image(self, source_path: str | Path, niche_id: str = "banner") -> str:
        src = Path(source_path)
        if not src.is_file():
            raise ValueError("Không tìm thấy file ảnh đã chọn.")
        ext = src.suffix.lower()
        if ext not in IMAGE_EXTS:
            raise ValueError("Chỉ hỗ trợ ảnh PNG, JPG, WEBP hoặc BMP.")
        self.banners_dir.mkdir(parents=True, exist_ok=True)
        dest = self.banners_dir / f"{slugify_id(niche_id)}-{int(time.time())}{ext}"
        shutil.copy2(src, dest)
        return str(dest)

    def reset_defaults(self) -> dict:
        with self._lock:
            data = self._default_data()
            self._write_locked(data)
            return data
