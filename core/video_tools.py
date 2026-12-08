"""Công cụ xử lý video tích hợp FFmpeg (imageio-ffmpeg): đo thông số, dò điểm cắt, trích khung, dựng clip, ghép & nâng 4K."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

ASPECTS = ("9:16", "16:9", "1:1", "4:3", "3:4")
RESOLUTIONS = ("720p", "1080p", "4K")
SHORT_SIDE = {"720p": 720, "1080p": 1080, "4K": 2160}
VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".webm")
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
CPU_VIDEO = ["-c:v", "libx264", "-preset", "medium", "-crf", "19"]


class VideoError(RuntimeError):
    pass


def ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        found = shutil.which("ffmpeg")
        if found:
            return found
    raise VideoError("Không tìm thấy FFmpeg. Hãy cài imageio-ffmpeg hoặc cài FFmpeg trên máy.")


def run_ffmpeg(args: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            creationflags=flags,
        )
    except subprocess.TimeoutExpired:
        raise VideoError("Xử lý video quá thời gian cho phép.") from None


def target_size(aspect: str = "9:16", resolution: str = "1080p") -> tuple[int, int]:
    a, b = (int(x) for x in (aspect if aspect in ASPECTS else "9:16").split(":"))
    short = SHORT_SIDE.get(resolution, 1080)
    if a >= b:
        w, h = round(short * a / b), short
    else:
        w, h = short, round(short * b / a)
    return w - w % 2, h - h % 2


def fit_filter(size: tuple[int, int], crop: bool = False) -> str:
    w, h = size
    if crop:
        return f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h},setsar=1"
    return f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1"


def probe(path: str | Path) -> dict:
    p = Path(path)
    if not p.is_file():
        raise VideoError(f"Không tìm thấy video: {p.name}")
    res = run_ffmpeg([ffmpeg(), "-hide_banner", "-i", str(p)], timeout=60)
    text = res.stderr or ""
    vid = re.search(r"Stream #\S+.*?Video:.*?(\d{2,5})x(\d{2,5})", text)
    if not vid:
        raise VideoError(f"Không đọc được luồng video từ {p.name}.")
    dur = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    seconds = int(dur[1]) * 3600 + int(dur[2]) * 60 + float(dur[3]) if dur else 0.0
    fps_m = re.search(r"(\d+(?:\.\d+)?)\s*fps", text)
    fps = float(fps_m.group(1)) if fps_m else 30.0
    return {
        "path": str(p),
        "name": p.name,
        "width": int(vid[1]),
        "height": int(vid[2]),
        "fps": round(fps, 3),
        "audio": bool(re.search(r"Stream #\S+.*?Audio:", text)),
        "duration": round(seconds, 3),
    }


def valid_mp4(path: str | Path) -> bool:
    p = Path(path)
    if not p.is_file() or p.suffix.lower() != ".mp4" or p.stat().st_size < 1024:
        return False
    try:
        info = probe(p)
        return info["width"] > 0 and info["height"] > 0 and info["duration"] > 0
    except VideoError:
        return False


def detect_cuts(path: str | Path, min_shot: float = 0.45, threshold: float = 0.18) -> list[dict]:
    """Dò điểm cắt cảnh của video mẫu bằng sai khác khung hình FFmpeg (32x18 RGB), không cần OpenCV."""
    info = probe(path)
    duration = float(info["duration"] or 0.0)
    if duration <= 0:
        return []
    width, height = 32, 18
    frame_bytes = width * height * 3
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    cmd = [
        ffmpeg(), "-hide_banner", "-nostats", "-v", "info",
        "-i", str(path), "-map", "0:v:0",
        "-vf", f"fps=8,scale={width}:{height}:flags=area,showinfo",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, creationflags=flags
    )
    pts_re = re.compile(r"pts_time:\s*(-?[\d.]+)")
    times: list[float] = []

    def _read_stderr():
        assert proc.stderr is not None
        for raw in proc.stderr:
            m = pts_re.search(raw.decode("utf-8", "replace"))
            if m:
                times.append(max(0.0, float(m.group(1))))

    reader = threading.Thread(target=_read_stderr, daemon=True)
    reader.start()

    scores: list[float] = []
    prev = None
    try:
        assert proc.stdout is not None
        while True:
            buf = proc.stdout.read(frame_bytes)
            if len(buf) < frame_bytes:
                break
            if prev is not None:
                diff = sum(abs(a - b) for a, b in zip(buf, prev)) / (frame_bytes * 255.0)
                scores.append(diff)
            prev = buf
        proc.wait(timeout=300)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if proc.stdout:
            proc.stdout.close()
        reader.join(timeout=5)
        if proc.stderr:
            proc.stderr.close()

    cuts = [0.0]
    if scores:
        mean = sum(scores) / len(scores)
        adaptive = max(threshold, mean * 2.4)
        for idx, score in enumerate(scores):
            t = times[idx + 1] if idx + 1 < len(times) else (idx + 1) / 8.0
            if score >= adaptive and (t - cuts[-1]) >= min_shot and (duration - t) >= min_shot:
                cuts.append(round(t, 3))

    shots = []
    edges = cuts + [round(duration, 3)]
    for i in range(len(edges) - 1):
        start, end = edges[i], edges[i + 1]
        if end - start >= 0.15:
            shots.append({"index": len(shots) + 1, "start": round(start, 3), "end": round(end, 3), "duration": round(end - start, 3)})
    if not shots:
        shots = [{"index": 1, "start": 0.0, "end": round(duration, 3), "duration": round(duration, 3)}]
    return shots


def extract_sample_frames(video_path: str | Path, shots: list[dict], out_dir: Path, max_frames: int = 12) -> list[str]:
    """Trích ảnh đại diện giữa từng cảnh của video mẫu để Claude / Codex quan sát phong cách dựng."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    selected = shots[:max_frames]
    for shot in selected:
        mid = round((shot["start"] + shot["end"]) / 2.0, 3)
        img = out_dir / f"shot_{shot['index']:02d}_{mid:.2f}s.jpg"
        res = run_ffmpeg(
            [ffmpeg(), "-hide_banner", "-y", "-ss", f"{mid:.3f}", "-i", str(video_path), "-frames:v", "1", "-q:v", "4", str(img)],
            timeout=60,
        )
        if res.returncode == 0 and img.is_file():
            saved.append(str(img))
    return saved


def extract_thumbnail(video_path: str | Path, dest_jpg: str | Path, at_second: float = 0.5) -> Path | None:
    """Trích 1 khung hình đại diện JPG sắc nét từ file video MP4 để hiển thị thẻ xem trước trên giao diện."""
    src = Path(video_path)
    dst = Path(dest_jpg)
    if not src.is_file():
        return None
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_file() and dst.stat().st_mtime >= src.stat().st_mtime and dst.stat().st_size > 500:
        return dst
    res = run_ffmpeg(
        [
            ffmpeg(), "-hide_banner", "-y",
            "-ss", f"{max(0.0, float(at_second)):.2f}",
            "-i", str(src),
            "-frames:v", "1",
            "-vf", "scale=480:-2:flags=lanczos",
            "-q:v", "3",
            str(dst),
        ],
        timeout=30,
    )
    if res.returncode == 0 and dst.is_file() and dst.stat().st_size > 200:
        return dst
    # Thử lại ở giây 0 nếu video ngắn hơn at_second
    res2 = run_ffmpeg(
        [ffmpeg(), "-hide_banner", "-y", "-i", str(src), "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "4", str(dst)],
        timeout=30,
    )
    return dst if (res2.returncode == 0 and dst.is_file() and dst.stat().st_size > 200) else None


def render_promo_clip(
    prompt: str,
    destination: str | Path,
    aspect: str = "9:16",
    duration: float = 5.0,
    resolution: str = "720p",
    source_media: str | Path | None = None,
    accent_hex: str = "#0D9488",
) -> Path:
    """Dựng nhanh 1 clip MP4 quảng bá bằng FFmpeg (từ ảnh/video nguồn hoặc khung nền thương hiệu + text overlay)."""
    dest = Path(destination)
    dest.parent.mkdir(parents=True, exist_ok=True)
    w, h = target_size(aspect, resolution)
    dur = max(2.0, min(30.0, float(duration or 5.0)))
    tmp = dest.with_name(dest.stem + ".part.mp4")

    # Tạo ảnh nền có chữ sắc nét bằng Pillow để không phụ thuộc font/drawtext của FFmpeg trên Windows
    from PIL import Image, ImageDraw, ImageFont

    overlay_png = dest.with_name(dest.stem + ".card.png")
    bg_hex = accent_hex.lstrip("#")
    r0, g0, b0 = int(bg_hex[0:2], 16), int(bg_hex[2:4], 16), int(bg_hex[4:6], 16)

    media_path = Path(source_media) if source_media else None
    is_video_src = bool(media_path and media_path.is_file() and media_path.suffix.lower() in VIDEO_EXTS)
    is_image_src = bool(media_path and media_path.is_file() and media_path.suffix.lower() in IMAGE_EXTS)

    try:
        if is_video_src:
            args = [
                ffmpeg(), "-hide_banner", "-y",
                "-i", str(media_path),
                "-t", f"{dur:.2f}",
                "-vf", f"{fit_filter((w, h), crop=True)},fps=30,format=yuv420p",
                *CPU_VIDEO, "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(tmp),
            ]
            res = run_ffmpeg(args, timeout=300)
        else:
            if is_image_src:
                base = Image.open(media_path).convert("RGB")
                ratio = max(w / base.width, h / base.height)
                resized = base.resize((int(base.width * ratio), int(base.height * ratio)), Image.Resampling.LANCZOS)
                left = max(0, (resized.width - w) // 2)
                top = max(0, (resized.height - h) // 2)
                canvas = resized.crop((left, top, left + w, top + h)).convert("RGBA")
                shade = Image.new("RGBA", (w, h), (10, 15, 22, 130))
                canvas = Image.alpha_composite(canvas, shade)
            else:
                canvas = Image.new("RGBA", (w, h), (12, 18, 24, 255))
                draw_bg = ImageDraw.Draw(canvas)
                for y in range(h):
                    t = y / max(h - 1, 1)
                    cr = int(r0 * (1 - 0.55 * t))
                    cg = int(g0 * (1 - 0.55 * t))
                    cb = int(b0 * (1 - 0.55 * t))
                    draw_bg.line([(0, y), (w, y)], fill=(cr, cg, cb, 255))

            draw = ImageDraw.Draw(canvas)
            pad = int(w * 0.08)
            box_top = int(h * 0.32)
            box_bot = int(h * 0.72)
            draw.rounded_rectangle([pad, box_top, w - pad, box_bot], radius=24, fill=(10, 16, 24, 185))

            # Cắt dòng gọn gàng
            font = ImageFont.load_default()
            for font_candidate in (
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "C:/Windows/Fonts/segoeui.ttf",
                "C:/Windows/Fonts/arialbd.ttf",
            ):
                if Path(font_candidate).is_file():
                    font = ImageFont.truetype(font_candidate, size=max(22, int(w * (0.042 if h >= w else 0.032))))
                    break

            words = str(prompt or "HanaFlow Video").strip().split()
            lines, cur = [], []
            max_chars = 22 if h >= w else 36
            for word in words:
                if sum(len(x) for x in cur) + len(cur) + len(word) > max_chars and cur:
                    lines.append(" ".join(cur))
                    cur = [word]
                else:
                    cur.append(word)
            if cur:
                lines.append(" ".join(cur))
            lines = lines[:7]

            y_cursor = box_top + int((box_bot - box_top - len(lines) * int(w * 0.062)) / 2)
            for line in lines:
                draw.text((pad + 28, max(box_top + 20, y_cursor)), line, fill=(245, 250, 255, 255), font=font)
                y_cursor += int(w * 0.062)

            canvas.convert("RGB").save(overlay_png, "PNG")
            frames = int(dur * 30)
            # Hiệu ứng zoom nhẹ kiểu Ken Burns mượt mà
            vf = (
                f"scale={w}:{h},zoompan=z='min(zoom+0.0008,1.08)':d={frames}:"
                f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps=30,format=yuv420p"
            )
            args = [
                ffmpeg(), "-hide_banner", "-y",
                "-loop", "1", "-i", str(overlay_png),
                "-f", "lavfi", "-t", f"{dur:.2f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
                "-t", f"{dur:.2f}",
                "-vf", vf,
                "-map", "0:v:0", "-map", "1:a:0",
                *CPU_VIDEO, "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", str(tmp),
            ]
            res = run_ffmpeg(args, timeout=300)
        if res.returncode != 0 or not tmp.is_file():
            tmp.unlink(missing_ok=True)
            raise VideoError(f"FFmpeg không dựng được clip: {(res.stderr or '')[-200:]}")
        os.replace(tmp, dest)
        return dest
    finally:
        overlay_png.unlink(missing_ok=True)


def stitch(sources: list[str | Path], destination: str | Path, aspect: str = "", resolution: str = "") -> Path:
    """Ghép nhiều clip thành một video hoàn chỉnh (tự đồng bộ kích thước, 30fps, giữ/tạo audio liền mạch)."""
    files = [Path(s) for s in sources if Path(s).is_file()]
    if len(files) < 2:
        raise VideoError("Cần ít nhất 2 video để ghép.")
    infos = [probe(f) for f in files]
    if aspect and resolution:
        size = target_size(aspect, resolution)
    else:
        size = (infos[0]["width"] - infos[0]["width"] % 2, infos[0]["height"] - infos[0]["height"] % 2)

    dest = Path(destination)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.stem + ".part.mp4")

    args = [ffmpeg(), "-hide_banner", "-y"]
    for f in files:
        args += ["-i", str(f)]
    filters, pairs, silent_idx = [], [], len(files)
    for idx, info in enumerate(infos):
        filters.append(f"[{idx}:v]{fit_filter(size, crop=True)},fps=30,format=yuv420p[v{idx}]")
        if info["audio"]:
            filters.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo[a{idx}]")
        else:
            args += ["-f", "lavfi", "-t", f"{max(info['duration'], 0.1):.3f}", "-i",
                     "anullsrc=channel_layout=stereo:sample_rate=48000"]
            filters.append(f"[{silent_idx}:a]anull[a{idx}]")
            silent_idx += 1
        pairs.append(f"[v{idx}][a{idx}]")
    filters.append(f"{''.join(pairs)}concat=n={len(files)}:v=1:a=1[v][a]")
    args += [
        "-filter_complex", ";".join(filters),
        "-map", "[v]", "-map", "[a]",
        *CPU_VIDEO, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(tmp),
    ]
    res = run_ffmpeg(args, timeout=1800)
    if res.returncode != 0 or not tmp.is_file():
        tmp.unlink(missing_ok=True)
        raise VideoError(f"FFmpeg ghép video thất bại: {(res.stderr or '')[-240:]}")
    os.replace(tmp, dest)
    return dest


def upscale(source: str | Path, destination: str | Path, aspect: str = "", resolution: str = "4K") -> Path:
    src, dest = Path(source), Path(destination)
    info = probe(src)
    if aspect in ASPECTS:
        size = target_size(aspect, resolution)
    else:
        short = SHORT_SIDE.get(resolution, 2160)
        w, h = info["width"], info["height"]
        size = (round(w * short / h), short) if w >= h else (short, round(h * short / w))
        size = (size[0] - size[0] % 2, size[1] - size[1] % 2)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.stem + ".part.mp4")
    args = [
        ffmpeg(), "-hide_banner", "-y", "-i", str(src),
        "-vf", fit_filter(size, crop=False),
        *CPU_VIDEO, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(tmp),
    ]
    res = run_ffmpeg(args, timeout=1800)
    if res.returncode != 0 or not tmp.is_file():
        tmp.unlink(missing_ok=True)
        raise VideoError(f"Nâng độ phân giải thất bại: {(res.stderr or '')[-200:]}")
    os.replace(tmp, dest)
    return dest


def auto_cut_by_blueprint(
    shots: list[dict],
    raw_clips: list[str | Path],
    destination: str | Path,
    size: tuple[int, int],
) -> Path:
    """Dựng nhanh video bằng FFmpeg cắt từng đoạn từ kho clip thô khớp đúng nhịp thời lượng của video mẫu."""
    clips = [Path(c) for c in raw_clips if Path(c).is_file()]
    if not clips or not shots:
        raise VideoError("Cần ít nhất 1 clip thô và bảng nhịp cắt của video mẫu.")
    clip_infos = [probe(c) for c in clips]
    dest = Path(destination)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = dest.parent / f".tmp_segments_{os.getpid()}"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    segments: list[Path] = []
    offsets = [0.0 for _ in clips]
    try:
        for i, shot in enumerate(shots):
            cidx = i % len(clips)
            cinfo = clip_infos[cidx]
            need = max(0.3, float(shot["duration"]))
            cdur = max(0.5, float(cinfo["duration"]))
            start = offsets[cidx] if offsets[cidx] + need <= cdur else 0.0
            offsets[cidx] = (start + need) % cdur
            seg = tmp_dir / f"seg_{i + 1:03d}.mp4"
            args = [
                ffmpeg(), "-hide_banner", "-y",
                "-stream_loop", "-1" if need > cdur else "0",
                "-ss", f"{start:.3f}", "-i", str(clips[cidx]),
                "-t", f"{need:.3f}",
                "-vf", f"{fit_filter(size, crop=True)},fps=30,format=yuv420p",
                *CPU_VIDEO,
            ]
            if cinfo["audio"]:
                args += ["-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "160k"]
            else:
                args += ["-f", "lavfi", "-t", f"{need:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
                         "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "128k", "-shortest"]
            args += ["-movflags", "+faststart", str(seg)]
            res = run_ffmpeg(args, timeout=300)
            if res.returncode != 0 or not seg.is_file():
                raise VideoError(f"Cắt đoạn {i + 1} lỗi: {(res.stderr or '')[-200:]}")
            segments.append(seg)
        if len(segments) == 1:
            os.replace(segments[0], dest)
            return dest
        return stitch(segments, dest)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
