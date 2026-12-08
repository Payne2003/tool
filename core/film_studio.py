"""Xưởng Làm Phim AI (Film Studio): quản lý dự án phim, storyboard nhiều cảnh, nhập SRT/JSON, tạo clip & ghép phim.

Kiến trúc học hỏi từ các xưởng làm phim mã nguồn mở nhiều sao nhất trên GitHub theo từng ngôn ngữ:
- Python (148k★): harry0703/MoneyPrinterTurbo — kịch bản, phụ đề, tạo clip & ghép tự động
- TypeScript (23.9k★): HBAI-Ltd/Toonflow-app & nexu-io/openmotion (19.1k★) & chatfire-AI/huobao-drama (18.3k★)
- CLI Agent Skills / Python (5.5k★, MIT): zenstory-ai/drama-skills — quy trình Visual Lock + Storyboard cho Claude Code / Codex
- JavaScript (2.6k★): xuanyustudio/LocalMiniDrama — sản xuất phim ngắn cục bộ
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from pathlib import Path

from . import video_tools
from .paths import data_root
from .workflows import WorkflowManager, short_name

GITHUB_FILM_STUDIOS = [
    {
        "language": "Python",
        "repo": "harry0703/MoneyPrinterTurbo",
        "stars": "148,270 ★",
        "license": "MIT",
        "role": "Tạo video ngắn tự động từ chủ đề (Script → Subtitle → Footage → Stitch)",
        "url": "https://github.com/harry0703/MoneyPrinterTurbo",
        "cli_install": "",
    },
    {
        "language": "TypeScript",
        "repo": "HBAI-Ltd/Toonflow-app",
        "stars": "23,911 ★",
        "license": "Open Source",
        "role": "Xưởng phim ngắn / truyện tranh AI: Kịch bản → Nhân vật → Storyboard → Video",
        "url": "https://github.com/HBAI-Ltd/Toonflow-app",
        "cli_install": "",
    },
    {
        "language": "TypeScript (CLI Agent)",
        "repo": "nexu-io/openmotion",
        "stars": "19,107 ★",
        "license": "Open Source",
        "role": "Studio video điều khiển bằng 22 AI Agent (Claude Code, Codex...) & 300+ Motion guides",
        "url": "https://github.com/nexu-io/openmotion",
        "cli_install": "",
    },
    {
        "language": "TypeScript / Go",
        "repo": "chatfire-AI/huobao-drama",
        "stars": "18,280 ★",
        "license": "MIT",
        "role": "1 câu ý tưởng → trọn bộ phim ngắn (Kịch bản, Thiết kế nhân vật, Phân cảnh, Dựng phim)",
        "url": "https://github.com/chatfire-AI/huobao-drama",
        "cli_install": "",
    },
    {
        "language": "Python / CLI Skills",
        "repo": "zenstory-ai/drama-skills",
        "stars": "5,493 ★",
        "license": "MIT",
        "role": "12 Agent Skills xưởng làm phim cho Claude Code & Codex (Visual Lock, Storyboard, Edit)",
        "url": "https://github.com/zenstory-ai/drama-skills",
        "cli_install": "npx skills add zenstory-ai/drama-skills -y -g",
    },
    {
        "language": "JavaScript",
        "repo": "xuanyustudio/LocalMiniDrama",
        "stars": "2,624 ★",
        "license": "Open Source",
        "role": "Xưởng phim ngắn AI chạy 100% cục bộ trên máy (Story → Storyboard → Video)",
        "url": "https://github.com/xuanyustudio/LocalMiniDrama",
        "cli_install": "",
    },
]

STYLES = [
    "Hoạt hình 2D vẽ tay kể chuyện",
    "Điện ảnh 3D Cinematic 4K",
    "Quảng bá sản phẩm thương mại (Commercial)",
    "Tài liệu thiên nhiên (National Geographic)",
    "Anime / Manhua màu nước",
]


def fmt_tc(seconds: float) -> str:
    s = max(0.0, float(seconds or 0.0))
    m, rem = divmod(s, 60.0)
    return f"{int(m)}:{rem:04.1f}"


def fmt_mmss(seconds: float) -> str:
    s = max(0, int(round(float(seconds or 0))))
    m, rem = divmod(s, 60)
    return f"{m}:{rem:02d}"


def parse_srt(text: str) -> list[dict]:
    """Đọc file phụ đề .srt → danh sách cảnh Storyboard có sẵn mốc thời gian & lời dẫn."""
    blocks = re.split(r"\r?\n\s*\r?\n", str(text or "").strip())
    scenes = []
    tc_re = re.compile(r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})")

    def _sec(h, m, s, ms):
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0

    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if len(lines) < 2:
            continue
        m = None
        body_start = 0
        for i, ln in enumerate(lines[:3]):
            m = tc_re.search(ln)
            if m:
                body_start = i + 1
                break
        if not m:
            continue
        start = _sec(*m.groups()[:4])
        end = _sec(*m.groups()[4:])
        dur = max(1.0, round(end - start, 1))
        narration = " ".join(lines[body_start:]).strip()
        if not narration:
            continue
        idx = len(scenes) + 1
        scenes.append(
            {
                "id": uuid.uuid4().hex[:8],
                "index": idx,
                "start": round(start, 1),
                "duration": dur,
                "character": f"Nhân vật · Cảnh {idx}",
                "narration_vi": narration,
                "image_prompt": f"Cinematic keyframe illustrating: {narration}",
                "video_prompt": f"Smooth natural camera motion matching scene {idx}: {narration}",
                "clip_path": "",
                "thumb_path": "",
                "status": "draft",
                "selected": True,
            }
        )
    return scenes


def _recompute_times(scenes: list[dict]) -> list[dict]:
    t = 0.0
    for idx, sc in enumerate(scenes, start=1):
        sc["index"] = idx
        sc["start"] = round(t, 1)
        dur = max(1.0, float(sc.get("duration") or 5.0))
        sc["duration"] = round(dur, 1)
        t += dur
    return scenes


def _default_demo_project() -> dict:
    scenes = _recompute_times(
        [
            {
                "id": "sc01",
                "duration": 5.5,
                "character": "Minh · Dân văn phòng",
                "narration_vi": "6 giờ sáng, chuông báo thức reo vang. Thay vì vội vã xếp hàng mua cà phê đắt đỏ ngoài quán...",
                "image_prompt": "Wide eye-level shot in warm golden morning sunlight: Minh stretches beside a minimalist wooden desk, soft window rays across an apartment studio, crisp editorial look.",
                "video_prompt": "Minh turns off the alarm slowly, glances at the morning sunlight streaming through curtains, gentle push-in camera movement, natural warm tones.",
                "clip_path": "",
                "thumb_path": "",
                "status": "draft",
                "selected": True,
            },
            {
                "id": "sc02",
                "duration": 5.0,
                "character": "Minh · Sản phẩm chủ lực",
                "narration_vi": "Chỉ cần đặt chiếc máy pha espresso cầm tay nhỏ gọn lên bàn, cho một viên nén cà phê rang mộc vào khoang.",
                "image_prompt": "Medium close-up shot on clean desk: Minh places a matte-black portable espresso maker next to a glass cup, crisp natural studio lighting, shallow depth of field.",
                "video_prompt": "Hands smoothly twist the chamber shut and click the power button with a soft emerald LED glow, subtle handheld macro pan.",
                "clip_path": "",
                "thumb_path": "",
                "status": "draft",
                "selected": True,
            },
            {
                "id": "sc03",
                "duration": 5.5,
                "character": "Cận cảnh · Chiết xuất Espresso",
                "narration_vi": "Áp suất 20 bar chiết xuất trọn vẹn lớp crema vàng óng thơm lừng chỉ sau đúng 45 giây chờ đợi.",
                "image_prompt": "Macro commercial product shot: rich dark espresso with thick golden-brown crema pouring into a crystal glass cup, delicate rising steam backlit by morning sun.",
                "video_prompt": "Slow-motion macro shot of velvety espresso stream swirling into thick crema, wisps of steam drifting upward, subtle dolly zoom.",
                "clip_path": "",
                "thumb_path": "",
                "status": "draft",
                "selected": True,
            },
            {
                "id": "sc04",
                "duration": 5.0,
                "character": "Minh · Trải nghiệm thực tế",
                "narration_vi": "Một ngụm đậm đà tỉnh táo ngay lập tức — tiết kiệm hàng triệu mỗi tháng mà hương vị chuẩn quán quen.",
                "image_prompt": "Medium shot: Minh takes a satisfied sip of fresh espresso by the sunlit balcony, relaxed confident expression, clean lifestyle commercial aesthetic.",
                "video_prompt": "Minh lifts the glass cup, takes a slow sip and smiles naturally while looking out over the city morning view, gentle arc camera move.",
                "clip_path": "",
                "thumb_path": "",
                "status": "draft",
                "selected": True,
            },
            {
                "id": "sc05",
                "duration": 5.0,
                "character": "Cảnh ngoài trời · Du lịch",
                "narration_vi": "Sạc USB-C tiện lợi, bỏ gọn vào balo — đi làm, cắm trại hay công tác xa đều có cà phê nóng mọi lúc.",
                "image_prompt": "Wide outdoor lifestyle shot at a misty pine mountain campsite: portable espresso maker brewing steaming coffee on a folding camp table overlooking sunrise valleys.",
                "video_prompt": "Camera glides gently over the camp table revealing the misty pine mountains behind the steaming cup, warm cinematic sunrise flare.",
                "clip_path": "",
                "thumb_path": "",
                "status": "draft",
                "selected": True,
            },
            {
                "id": "sc06",
                "duration": 5.0,
                "character": "Kết cảnh · Kêu gọi hành động",
                "narration_vi": "Nhấn ngay giỏ hàng bên dưới để nhận ưu đãi ra mắt hôm nay kèm bộ quà tặng ly giữ nhiệt cao cấp!",
                "image_prompt": "Hero commercial tabletop packshot: matte-black portable espresso maker beside a crystal espresso cup and roasted coffee beans on warm stone surface, emerald accent rim light.",
                "video_prompt": "Smooth slow orbit around the hero product packshot as soft golden rim light sweeps across the metallic body, crisp commercial finish.",
                "clip_path": "",
                "thumb_path": "",
                "status": "draft",
                "selected": True,
            },
        ]
    )
    return {
        "id": "mau-quang-ba-ca-phe",
        "title": "Quảng Bá Máy Pha Cà Phê Mini (Mẫu Xưởng Phim)",
        "style": "Quảng bá sản phẩm thương mại (Commercial)",
        "aspect": "16:9",
        "status": "draft",
        "final_video": "",
        "created_at": int(time.time()),
        "scenes": scenes,
    }


class FilmStudioStore:
    def __init__(self, data: Path | None = None, output_dir_getter=None, api_key_getter=None, muse_store=None):
        self.root = Path(data) if data else data_root()
        self.path = self.root / "film_projects.json"
        self.thumbs_dir = self.root / "thumbs"
        self.output_dir_getter = output_dir_getter or (lambda: self.root / "films")
        self.api_key_getter = api_key_getter or (lambda: "")
        self.muse_store = muse_store
        self.lock = threading.Lock()
        self.rendering = False
        self._stop = threading.Event()
        self._worker: threading.Thread | None = None
        self.last_message = "Xưởng Làm Phim AI sẵn sàng."

    def _read_locked(self) -> list[dict]:
        if not self.path.is_file():
            items = [_default_demo_project()]
            self._write_locked(items)
            return items
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, list) else [_default_demo_project()]
        except (OSError, ValueError):
            return [_default_demo_project()]

    def _write_locked(self, projects: list[dict]):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(projects, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def list_projects(self) -> list[dict]:
        with self.lock:
            return [dict(p, scenes=[dict(s) for s in p.get("scenes") or []]) for p in self._read_locked()]

    def get_project(self, project_id: str) -> dict | None:
        for p in self.list_projects():
            if p["id"] == project_id:
                return p
        return None

    def project_stats(self, project: dict) -> dict:
        scenes = project.get("scenes") or []
        total_sec = sum(float(s.get("duration") or 0) for s in scenes)
        clips = sum(1 for s in scenes if s.get("clip_path") and Path(s["clip_path"]).is_file())
        thumbs = sum(1 for s in scenes if s.get("thumb_path") and Path(s["thumb_path"]).is_file())
        return {
            "count": len(scenes),
            "duration": round(total_sec, 1),
            "duration_text": fmt_mmss(total_sec),
            "clips": clips,
            "thumbs": thumbs,
            "done": bool(scenes and clips == len(scenes)),
        }

    def save_project(self, project: dict) -> dict:
        with self.lock:
            items = self._read_locked()
            pid = str(project.get("id") or "").strip() or f"{short_name(project.get('title') or 'film')}-{uuid.uuid4().hex[:5]}"
            project["id"] = pid
            project["scenes"] = _recompute_times(project.get("scenes") or [])
            idx = next((i for i, p in enumerate(items) if p["id"] == pid), None)
            if idx is None:
                items.insert(0, project)
            else:
                items[idx] = project
            self._write_locked(items)
            return project

    def delete_project(self, project_id: str) -> bool:
        with self.lock:
            items = self._read_locked()
            kept = [p for p in items if p["id"] != project_id]
            if len(kept) == len(items):
                return False
            self._write_locked(kept)
            return True

    def create_from_srt(self, srt_path: str | Path, title: str = "", aspect: str = "16:9", style: str = "") -> dict:
        p = Path(srt_path)
        if not p.is_file():
            raise ValueError("Không tìm thấy file .srt.")
        scenes = parse_srt(p.read_text(encoding="utf-8", errors="replace"))
        if not scenes:
            raise ValueError("File .srt không có câu phụ đề hợp lệ.")
        return self.save_project(
            {
                "title": title.strip() or p.stem,
                "style": style or STYLES[0],
                "aspect": aspect if aspect in video_tools.ASPECTS else "16:9",
                "status": "draft",
                "final_video": "",
                "created_at": int(time.time()),
                "scenes": scenes,
            }
        )

    def import_storyboard_json(self, json_path: str | Path) -> dict:
        p = Path(json_path)
        data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        raw_scenes = data.get("scenes") if isinstance(data, dict) else (data if isinstance(data, list) else [])
        scenes = []
        for idx, s in enumerate(raw_scenes, start=1):
            if not isinstance(s, dict):
                continue
            prompt_en = str(s.get("image_prompt") or s.get("prompt") or "").strip()
            video_en = str(s.get("video_prompt") or s.get("prompt") or prompt_en).strip()
            narr = str(s.get("narration_vi") or s.get("voiceover_vi") or s.get("narration") or f"Cảnh {idx}").strip()
            scenes.append(
                {
                    "id": uuid.uuid4().hex[:8],
                    "duration": float(s.get("duration") or 5.5),
                    "character": str(s.get("character") or f"Cảnh {idx}"),
                    "narration_vi": narr,
                    "image_prompt": prompt_en,
                    "video_prompt": video_en,
                    "clip_path": "",
                    "thumb_path": "",
                    "status": "draft",
                    "selected": True,
                }
            )
        if not scenes:
            raise ValueError("File JSON không chứa danh sách cảnh hợp lệ.")
        title = (data.get("title") if isinstance(data, dict) else "") or p.stem
        style = (data.get("style") if isinstance(data, dict) else "") or STYLES[0]
        aspect = (data.get("aspect") if isinstance(data, dict) else "") or "16:9"
        return self.save_project(
            {
                "title": str(title)[:90],
                "style": str(style)[:80],
                "aspect": aspect if aspect in video_tools.ASPECTS else "16:9",
                "status": "draft",
                "final_video": "",
                "created_at": int(time.time()),
                "scenes": scenes,
            }
        )

    def create_draft_project(self, title: str, topic: str, num_scenes: int = 6, aspect: str = "16:9", style: str = "") -> dict:
        n = max(1, min(30, int(num_scenes or 6)))
        scenes = []
        for i in range(1, n + 1):
            scenes.append(
                {
                    "id": uuid.uuid4().hex[:8],
                    "duration": 5.0,
                    "character": f"Nhân vật chính · Cảnh {i}",
                    "narration_vi": f"Cảnh {i}: {topic[:120]}" if i == 1 else f"Diễn biến cảnh {i} cho chủ đề: {topic[:100]}",
                    "image_prompt": f"Scene {i} keyframe ({style or STYLES[0]}): {topic[:160]}",
                    "video_prompt": f"Smooth cinematic motion for scene {i}: {topic[:160]}",
                    "clip_path": "",
                    "thumb_path": "",
                    "status": "draft",
                    "selected": True,
                }
            )
        return self.save_project(
            {
                "title": title.strip() or topic[:60] or "Dự án phim mới",
                "style": style or STYLES[0],
                "aspect": aspect if aspect in video_tools.ASPECTS else "16:9",
                "status": "draft",
                "final_video": "",
                "created_at": int(time.time()),
                "scenes": scenes,
            }
        )

    def update_scene(self, project_id: str, scene_id: str, updates: dict) -> dict | None:
        with self.lock:
            items = self._read_locked()
            for p in items:
                if p["id"] != project_id:
                    continue
                for sc in p.get("scenes") or []:
                    if sc["id"] == scene_id:
                        sc.update(updates)
                        break
                p["scenes"] = _recompute_times(p.get("scenes") or [])
                self._write_locked(items)
                return p
        return None

    def launch_cli_film_agents(
        self,
        workflows: WorkflowManager,
        title: str,
        topic: str,
        num_scenes: int = 8,
        aspect: str = "16:9",
        style: str = "",
        engine: str = "auto",
        on_line=None,
        on_done=None,
    ) -> dict:
        slug_proj = f"{short_name(title or topic)}-{time.strftime('%H%M%S')}"
        out_json = workflows.home / "output" / "film-studio" / slug_proj / "film_storyboard.json"
        prompt = (
            f"TẠO DỰ ÁN XƯỞNG LÀM PHIM AI: «{title or topic[:60]}».\n"
            f"- Ý tưởng / nội dung: {topic}\n"
            f"- Số cảnh mục tiêu: {num_scenes} cảnh (mỗi cảnh 5–7 giây).\n"
            f"- Phong cách hình ảnh: {style or STYLES[0]}.\n"
            f"- Tỷ lệ khung hình: {aspect}.\n"
            f"- Thực hiện đủ 3 giai đoạn (Biên kịch → Khóa ngoại hình nhân vật Visual Lock → Storyboard JSON).\n"
            f"- BẮT BUỘC ghi file kết quả JSON chuẩn tại: output/film-studio/{slug_proj}/film_storyboard.json"
        )

        def _after(code: int):
            if code == 0 and out_json.is_file():
                try:
                    proj = self.import_storyboard_json(out_json)
                    self.last_message = f"[Xưởng Phim] AI Agent đã tạo xong dự án «{proj['title']}» ({len(proj['scenes'])} cảnh)."
                except Exception as err:
                    self.last_message = f"[Xưởng Phim] Không nạp được JSON từ CLI: {err}"
            if on_done:
                on_done(code, str(out_json))

        return workflows.run("film-studio", engine=engine, mode="run", topic=prompt, on_line=on_line, on_done=_after)

    def render_project_clips(
        self,
        project_id: str,
        only_scene_ids: list[str] | None = None,
        resolution: str = "720p",
        engine: str = "ffmpeg",
        on_progress=None,
    ):
        """Tạo clip MP4 + trích khung hình xem trước thật cho các cảnh trong dự án (FFmpeg hoặc Muse Chrome + Proxy)."""
        proj = self.get_project(project_id)
        if not proj:
            raise ValueError("Không tìm thấy dự án phim.")
        if self.rendering:
            raise ValueError("Xưởng phim đang tạo clip, vui lòng đợi xong.")
        if engine == "muse":
            if not self.muse_store or not self.muse_store.list_runnable_accounts():
                raise ValueError("Chưa có tài khoản Muse sẵn sàng. Vào tab Muse & Proxy thêm nick và đăng nhập Chrome trước.")
        self._stop.clear()
        self.rendering = True

        def _worker():
            import shutil
            browser = None
            acc_id = ""
            try:
                out_dir = Path(self.output_dir_getter()) / proj["id"]
                out_dir.mkdir(parents=True, exist_ok=True)
                target_ids = set(only_scene_ids) if only_scene_ids else {
                    s["id"] for s in proj["scenes"] if s.get("selected", True)
                }
                targets = [s for s in proj["scenes"] if s["id"] in target_ids]
                palette = ["#0D9488", "#0284C7", "#D97706", "#E11D48", "#4F46E5", "#0F766E"]
                muse_accounts = self.muse_store.list_runnable_accounts() if (engine == "muse" and self.muse_store) else []

                for i, sc in enumerate(targets, start=1):
                    if self._stop.is_set():
                        break
                    self.last_message = f"[Xưởng Phim] Đang tạo clip #{sc['index']}/{len(proj['scenes'])} ({proj['title']})…"
                    self.update_scene(project_id, sc["id"], {"status": "rendering"})
                    clip_file = out_dir / f"scene_{sc['index']:02d}_{sc['id']}.mp4"
                    thumb_file = self.thumbs_dir / f"{proj['id']}_{sc['id']}.jpg"
                    try:
                        if engine == "muse" and muse_accounts:
                            acc = muse_accounts[(i - 1) % len(muse_accounts)]
                            if browser is not None and acc["id"] != acc_id:
                                browser.close()
                                browser = None
                            acc_id = acc["id"]
                            dl_dir = self.root / "muse_downloads" / acc_id / f"film_{proj['id']}_{sc['id']}"
                            if browser is None:
                                browser = self.muse_store.open_browser_for(
                                    acc_id,
                                    downloads=dl_dir,
                                    phase=lambda msg, idx=sc["index"]: setattr(
                                        self, "last_message", f"[Xưởng Phim · Muse #{idx}] {msg}"[:220]
                                    ),
                                )
                            else:
                                browser.set_download_directory(dl_dir)
                            self.muse_store.set_runtime_state(acc_id, state="busy", detail=f"Xưởng Phim cảnh #{sc['index']}")
                            prompt_text = sc.get("video_prompt") or sc.get("image_prompt") or sc.get("narration_vi") or f"Scene {sc['index']}"
                            downloaded = browser.generate(
                                prompt=prompt_text,
                                aspect=proj.get("aspect", "16:9"),
                                duration=int(round(float(sc.get("duration") or 5.0))),
                                stop_event=self._stop,
                            )
                            shutil.move(str(downloaded), str(clip_file))
                            self.muse_store.increment_stat(acc_id, done=1)
                            self.muse_store.set_runtime_state(acc_id, state="ready", health="LIVE", detail="Sẵn sàng tạo video.")
                        else:
                            video_tools.render_promo_clip(
                                prompt=sc.get("narration_vi") or sc.get("video_prompt") or f"Scene {sc['index']}",
                                destination=clip_file,
                                aspect=proj.get("aspect", "16:9"),
                                duration=float(sc.get("duration") or 5.0),
                                resolution=resolution,
                                accent_hex=palette[(sc["index"] - 1) % len(palette)],
                            )
                        thumb = video_tools.extract_thumbnail(clip_file, thumb_file, at_second=0.5)
                        self.update_scene(
                            project_id,
                            sc["id"],
                            {"clip_path": str(clip_file), "thumb_path": str(thumb) if thumb else "", "status": "done"},
                        )
                    except Exception as err:
                        self.update_scene(project_id, sc["id"], {"status": "error"})
                        self.last_message = f"[Xưởng Phim] Lỗi cảnh #{sc['index']}: {err}"
                        if engine == "muse" and acc_id and self.muse_store:
                            self.muse_store.increment_stat(acc_id, failed=1)
                            self.muse_store.set_runtime_state(acc_id, state="ready", detail=str(err)[:200])
                    if on_progress:
                        on_progress(i, len(targets))
                updated = self.get_project(project_id)
                if updated:
                    st = self.project_stats(updated)
                    updated["status"] = "done" if st["done"] else "draft"
                    self.save_project(updated)
                    self.last_message = f"[Xưởng Phim] {updated['title']}: đã hoàn thành {st['clips']}/{st['count']} clip."
            finally:
                if browser is not None:
                    browser.close()
                if acc_id and self.muse_store:
                    cur = self.muse_store.get(acc_id)
                    if cur and cur.get("state") == "busy":
                        self.muse_store.set_runtime_state(acc_id, state="ready", detail="Sẵn sàng tạo video.")
                self.rendering = False

        self._worker = threading.Thread(target=_worker, daemon=True)
        self._worker.start()

    def wait_render(self, timeout: float | None = None):
        if self._worker:
            self._worker.join(timeout=timeout)

    def stop_render(self):
        self._stop.set()

    def stitch_project(self, project_id: str) -> Path:
        proj = self.get_project(project_id)
        if not proj:
            raise ValueError("Không tìm thấy dự án phim.")
        clips = [s["clip_path"] for s in proj["scenes"] if s.get("clip_path") and Path(s["clip_path"]).is_file()]
        if len(clips) < 2:
            raise ValueError("Cần ít nhất 2 cảnh đã tạo clip để ghép thành phim.")
        out_dir = Path(self.output_dir_getter()) / proj["id"]
        dest = out_dir / f"{short_name(proj['title'])}_phim_{time.strftime('%Y%m%d-%H%M%S')}.mp4"
        result = video_tools.stitch(clips, dest)
        proj["final_video"] = str(result)
        proj["status"] = "done"
        self.save_project(proj)
        info = video_tools.probe(result)
        self.last_message = f"[Xưởng Phim] {proj['title']}: đã dựng {result.name} ({int(round(info['duration']))}s)"
        return result
