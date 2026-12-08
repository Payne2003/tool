"""Tự động Edit Video theo Video Mẫu (Reference-Guided Auto-Edit bằng Claude Code / Codex CLI + FFmpeg).

Quy trình 2 bước rõ ràng:
1. Phân tích video mẫu (FFmpeg tích hợp):
   - Đo thông số (độ phân giải, FPS, thời lượng, audio).
   - Tự dò các điểm cắt cảnh (scene cuts) → bảng nhịp dựng `edit_blueprint.json`.
   - Trích khung hình tiêu biểu (`sample_frames/`) để Claude / Codex nhìn trực tiếp bố cục & phong cách video mẫu.
   - Đọc danh sách clip thô người dùng chọn → `raw_clips.json`.
2. Thực thi Edit tự động:
   - Chế độ AI Agent (Claude Code / Codex CLI): chạy workflow `auto-edit` để AI tự chọn đoạn đẹp nhất từ clip thô,
     viết & chạy lệnh FFmpeg cắt ghép đúng nhịp video mẫu, xuất `output/auto-edit/<project>/final_edited.mp4`.
   - Chế độ Dựng nhanh FFmpeg ngay: cắt ghép tự động theo đúng mốc thời lượng của `edit_blueprint.json` trong vài giây.
"""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from . import video_tools
from .workflows import WorkflowManager, short_name


class AutoEditError(ValueError):
    pass


def analyze_sample(sample_video: str | Path, out_frames_dir: Path | None = None) -> dict:
    """Đo thông số + nhịp cắt cảnh của video mẫu."""
    src = Path(sample_video)
    if not src.is_file():
        raise AutoEditError("Không tìm thấy file video mẫu.")
    info = video_tools.probe(src)
    shots = video_tools.detect_cuts(src)
    frames = video_tools.extract_sample_frames(src, shots, out_frames_dir) if out_frames_dir else []
    avg_shot = round(sum(s["duration"] for s in shots) / max(len(shots), 1), 2)
    cpm = round(len(shots) * 60.0 / max(info["duration"], 0.1), 1)
    aspect = "9:16" if info["height"] > info["width"] else ("1:1" if info["height"] == info["width"] else "16:9")
    return {
        "sample": info,
        "aspect": aspect,
        "shot_count": len(shots),
        "avg_shot_seconds": avg_shot,
        "cuts_per_minute": cpm,
        "shots": shots,
        "sample_frames": frames,
    }


def prepare_edit_project(
    workspace: Path,
    sample_video: str | Path,
    raw_clips: list[str | Path],
    target_aspect: str = "auto",
    instructions: str = "",
) -> dict:
    """Chuẩn bị gói phân tích video mẫu + danh sách clip thô trong <workspace>/auto-edit/<project>/."""
    src = Path(sample_video)
    if not src.is_file():
        raise AutoEditError("Vui lòng chọn file video mẫu trước.")
    valid_clips = [Path(c) for c in raw_clips if Path(c).is_file() and Path(c).suffix.lower() in video_tools.VIDEO_EXTS]
    if not valid_clips:
        raise AutoEditError("Vui lòng chọn ít nhất 1 video / clip thô cần dựng.")

    proj_name = f"{short_name(src.name)}-{time.strftime('%H%M%S')}"
    proj_dir = Path(workspace) / "auto-edit" / proj_name
    frames_dir = proj_dir / "sample_frames"
    clips_dir = proj_dir / "raw_clips"
    out_dir = Path(workspace) / "output" / "auto-edit" / proj_name
    for d in (frames_dir, clips_dir, out_dir):
        d.mkdir(parents=True, exist_ok=True)

    # Phân tích video mẫu
    blueprint = analyze_sample(src, out_frames_dir=frames_dir)

    # Chép video mẫu và các clip thô (hoặc lưu đường dẫn tuyệt đối)
    sample_copy = proj_dir / f"sample{src.suffix.lower()}"
    shutil.copy2(src, sample_copy)

    clips_meta = []
    for idx, clip in enumerate(valid_clips, start=1):
        dst = clips_dir / f"clip_{idx:02d}_{short_name(clip.name)}{clip.suffix.lower()}"
        shutil.copy2(clip, dst)
        cinfo = video_tools.probe(dst)
        cinfo["index"] = idx
        cinfo["rel_path"] = dst.relative_to(workspace).as_posix()
        clips_meta.append(cinfo)

    chosen_aspect = blueprint["aspect"] if target_aspect == "auto" else target_aspect
    final_output = out_dir / "final_edited.mp4"

    manifest = {
        "project": proj_name,
        "workspace": str(workspace),
        "sample_rel": sample_copy.relative_to(workspace).as_posix(),
        "output_rel": final_output.relative_to(workspace).as_posix(),
        "output_abs": str(final_output),
        "target_aspect": chosen_aspect,
        "instructions": str(instructions or "").strip(),
        "blueprint": blueprint,
        "raw_clips": clips_meta,
    }
    (proj_dir / "edit_blueprint.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def run_auto_edit_cli(
    workflows: WorkflowManager,
    manifest: dict,
    engine: str = "auto",
    on_line=None,
    on_done=None,
) -> dict:
    """Kích hoạt workflow `auto-edit` bằng Claude Code hoặc Codex CLI để tự động dựng video theo blueprint."""
    rel_bp = f"auto-edit/{manifest['project']}/edit_blueprint.json"
    bp = manifest["blueprint"]
    topic = (
        f"DỰ ÁN TỰ ĐỘNG EDIT VIDEO THEO VIDEO MẪU: «{manifest['project']}».\n"
        f"- Đọc file blueprint: {rel_bp} (chứa thông số video mẫu, {bp['shot_count']} mốc cắt cảnh trung bình "
        f"{bp['avg_shot_seconds']}s/cảnh, ảnh mẫu trong auto-edit/{manifest['project']}/sample_frames/, và "
        f"{len(manifest['raw_clips'])} clip thô trong auto-edit/{manifest['project']}/raw_clips/).\n"
        f"- Tỷ lệ khung hình đích: {manifest['target_aspect']}.\n"
        f"- Yêu cầu dựng bổ sung: {manifest['instructions'] or 'Bám sát nhịp cắt, tiết tấu và bố cục của video mẫu.'}\n"
        f"- Chạy FFmpeg dựng trực tiếp và xuất video thành phẩm tại: {manifest['output_rel']}\n"
        f"- Ghi báo cáo ngắn gọn (các đoạn đã chọn, lệnh FFmpeg đã dùng) vào output/auto-edit/{manifest['project']}/edit_plan.md."
    )
    return workflows.run("auto-edit", engine=engine, mode="run", topic=topic, on_line=on_line, on_done=on_done)


def quick_ffmpeg_edit(manifest: dict, resolution: str = "1080p") -> Path:
    """Dựng nhanh bằng FFmpeg khớp đúng từng mốc thời lượng của video mẫu mà không cần chờ LLM."""
    bp = manifest["blueprint"]
    size = video_tools.target_size(manifest["target_aspect"], resolution)
    raw_paths = [c["path"] for c in manifest["raw_clips"]]
    return video_tools.auto_cut_by_blueprint(bp["shots"], raw_paths, manifest["output_abs"], size)
