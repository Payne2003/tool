"""Hàng đợi Tạo Video Hàng Loạt (Batch Video Queue):
- Nhập hàng loạt 1–200 prompt (gõ trực tiếp, .txt, .json xuất từ CLI / HanaMedia).
- Hỗ trợ 2 bộ máy tạo video:
  1) Google Veo 3 API (Veo 3.1 Fast / Quality qua Gemini API Key — không cần Chrome/Selenium).
  2) FFmpeg Promo Render (dựng hàng loạt video ngắn 9:16 / 16:9 / 1:1 cục bộ từ ảnh/clip + text overlay, miễn phí & offline).
- Tích hợp ghép toàn bộ video đã xong (stitch) và nâng độ phân giải 1080p / 4K.
"""
from __future__ import annotations

import json
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from . import video_tools
from .paths import data_root

VEO_BASE = "https://generativelanguage.googleapis.com/v1beta/"
VEO_MODELS = {
    "Veo 3.1 - Fast": "veo-3.1-fast-generate-preview",
    "Veo 3.1 - Quality": "veo-3.1-generate-preview",
}
OPERATION_RE = re.compile(r"models/[a-zA-Z0-9._-]+/operations/[a-zA-Z0-9._-]+")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def veo_request(method: str, url: str, key: str, payload: dict | None = None) -> bytes:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != "generativelanguage.googleapis.com":
        raise ValueError("Địa chỉ Google Veo API không hợp lệ.")
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"x-goog-api-key": key}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    opener = urllib.request.build_opener(_NoRedirect(), urllib.request.HTTPSHandler(context=_ssl_context()))
    try:
        with opener.open(req, timeout=60) as resp:
            return resp.read(201_000_000)
    except urllib.error.HTTPError as err:
        if method == "GET" and err.code in (301, 302, 303, 307, 308):
            target = urljoin(url, err.headers.get("Location", ""))
            dst = urlsplit(target)
            if dst.scheme == "https" and dst.hostname == "storage.googleapis.com":
                with opener.open(target, timeout=90) as resp:
                    return resp.read(201_000_000)
            raise ValueError("Địa chỉ tải video Google không hợp lệ.") from None
        raise ValueError(f"Google Veo API trả lỗi HTTP {err.code}. Kiểm tra API key và hạn mức.") from None
    except OSError as err:
        raise ValueError(f"Không kết nối được Google Veo API: {err}") from None


def parse_prompts_input(text: str) -> list[dict]:
    """Tách danh sách prompt từ văn bản thuần (mỗi dòng / cách nhau bằng ---) hoặc JSON (HanaFlow / HanaMedia)."""
    raw = str(text or "").strip()
    if not raw:
        return []
    if raw.startswith("{") or raw.startswith("["):
        try:
            obj = json.loads(raw)
            scenes = obj.get("scenes") if isinstance(obj, dict) else (obj if isinstance(obj, list) else [])
            out = []
            for idx, item in enumerate(scenes, start=1):
                if isinstance(item, str) and item.strip():
                    out.append({"title": f"Cảnh {idx}", "prompt": item.strip(), "duration": 5})
                elif isinstance(item, dict):
                    prompt = str(item.get("prompt") or item.get("text") or "").strip()
                    if prompt:
                        out.append(
                            {
                                "title": f"Cảnh {item.get('scene') or idx}",
                                "prompt": prompt,
                                "duration": int(float(item.get("duration") or 5)),
                            }
                        )
            if out:
                return out
        except ValueError:
            pass
    if "\n---" in raw:
        chunks = [c.strip() for c in re.split(r"\n\s*---+\s*\n", raw) if c.strip()]
    else:
        chunks = [line.strip() for line in raw.splitlines() if line.strip()]
    return [{"title": f"Video {i}", "prompt": c, "duration": 5} for i, c in enumerate(chunks, start=1)]


class BatchVideoManager:
    def __init__(self, data: Path | None = None, output_dir_getter=None, api_key_getter=None):
        self.root = Path(data) if data else data_root()
        self.path = self.root / "video_queue.json"
        self.output_dir_getter = output_dir_getter or (lambda: self.root / "videos")
        self.api_key_getter = api_key_getter or (lambda: "")
        self.lock = threading.Lock()
        self.running = False
        self._stop = threading.Event()
        self._worker: threading.Thread | None = None
        self._recover_interrupted()

    def _read_locked(self) -> list[dict]:
        if not self.path.is_file():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, list) else []
        except (OSError, ValueError):
            return []

    def _write_locked(self, jobs: list[dict]):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def _recover_interrupted(self):
        with self.lock:
            jobs = self._read_locked()
            changed = False
            for j in jobs:
                if j.get("status") == "running":
                    j["status"] = "waiting"
                    j["detail"] = "Phục hồi sau khi tắt app — sẵn sàng chạy lại."
                    changed = True
            if changed:
                self._write_locked(jobs)

    def list_jobs(self) -> list[dict]:
        with self.lock:
            return [dict(j) for j in self._read_locked()]

    def summary(self) -> dict:
        jobs = self.list_jobs()
        counts = {"total": len(jobs), "waiting": 0, "running": 0, "done": 0, "error": 0}
        for j in jobs:
            st = j.get("status", "waiting")
            if st in counts:
                counts[st] += 1
        counts["is_running"] = self.running
        return counts

    def enqueue(
        self,
        text_or_items,
        engine: str = "ffmpeg",
        model: str = "Veo 3.1 - Fast",
        aspect: str = "9:16",
        resolution: str = "720p",
        duration: int = 5,
        source_media: str = "",
    ) -> list[dict]:
        items = parse_prompts_input(text_or_items) if isinstance(text_or_items, str) else list(text_or_items or [])
        if not 1 <= len(items) <= 200:
            raise ValueError("Nhập từ 1 đến 200 prompt mỗi lần.")
        if engine not in ("ffmpeg", "veo"):
            raise ValueError("Chế độ tạo video chỉ hỗ trợ 'ffmpeg' hoặc 'veo'.")
        if aspect not in video_tools.ASPECTS:
            aspect = "9:16"
        created = []
        with self.lock:
            jobs = self._read_locked()
            seq = len(jobs)
            for item in items:
                seq += 1
                prompt = str(item.get("prompt") or "").strip()
                if not prompt:
                    continue
                job = {
                    "id": uuid.uuid4().hex[:10],
                    "title": str(item.get("title") or f"Video {seq}")[:60],
                    "prompt": prompt[:5000],
                    "engine": engine,
                    "model": model if model in VEO_MODELS else "Veo 3.1 - Fast",
                    "aspect": aspect,
                    "resolution": resolution if resolution in video_tools.RESOLUTIONS else "720p",
                    "duration": int(item.get("duration") or duration or 5),
                    "source_media": str(source_media or ""),
                    "status": "waiting",
                    "detail": "Đang chờ trong hàng đợi",
                    "output_path": "",
                    "created_at": int(time.time()),
                }
                jobs.append(job)
                created.append(job)
            self._write_locked(jobs)
        return created

    def enqueue_from_file(self, file_path: str | Path, **kwargs) -> list[dict]:
        text = Path(file_path).read_text(encoding="utf-8", errors="replace")
        return self.enqueue(text, **kwargs)

    def _update_job(self, job_id: str, **fields):
        with self.lock:
            jobs = self._read_locked()
            for j in jobs:
                if j["id"] == job_id:
                    j.update(fields)
                    break
            self._write_locked(jobs)

    def retry_errors(self) -> int:
        count = 0
        with self.lock:
            jobs = self._read_locked()
            for j in jobs:
                if j.get("status") == "error":
                    j["status"] = "waiting"
                    j["detail"] = "Đưa về hàng đợi để chạy lại"
                    count += 1
            if count:
                self._write_locked(jobs)
        return count

    def delete_jobs(self, job_ids: list[str] | None = None, only_finished: bool = False) -> int:
        removed = 0
        id_set = set(job_ids or [])
        with self.lock:
            jobs = self._read_locked()
            kept = []
            for j in jobs:
                if j.get("status") == "running":
                    kept.append(j)
                    continue
                if only_finished and j.get("status") in ("done", "error"):
                    removed += 1
                    continue
                if id_set and j["id"] in id_set:
                    removed += 1
                    continue
                kept.append(j)
            self._write_locked(kept)
        return removed

    def start(self):
        with self.lock:
            if self.running:
                return
            waiting = [j for j in self._read_locked() if j.get("status") == "waiting"]
            if not waiting:
                raise ValueError("Không có video nào đang chờ trong hàng đợi.")
            if any(j["engine"] == "veo" for j in waiting) and not str(self.api_key_getter() or "").strip():
                raise ValueError("Chưa nhập Google Gemini API Key cho Veo 3 (vào tab Cài đặt hoặc chọn chế độ FFmpeg Promo).")
            self._stop.clear()
            self.running = True
            self._worker = threading.Thread(target=self._run_loop, daemon=True)
            self._worker.start()

    def stop(self):
        self._stop.set()

    def wait(self, timeout: float | None = None):
        if self._worker:
            self._worker.join(timeout=timeout)

    def _next_waiting(self) -> dict | None:
        with self.lock:
            for j in self._read_locked():
                if j.get("status") == "waiting":
                    j["status"] = "running"
                    j["detail"] = "Đang khởi tạo…"
                    jobs = self._read_locked()
                    for item in jobs:
                        if item["id"] == j["id"]:
                            item["status"] = "running"
                            item["detail"] = "Đang khởi tạo…"
                    self._write_locked(jobs)
                    return dict(j)
        return None

    def _run_loop(self):
        try:
            while not self._stop.is_set():
                job = self._next_waiting()
                if not job:
                    break
                try:
                    out_dir = Path(self.output_dir_getter())
                    out_dir.mkdir(parents=True, exist_ok=True)
                    safe_title = re.sub(r"[^a-zA-Z0-9_-]+", "_", job["title"]).strip("_") or "video"
                    dest = out_dir / f"{safe_title}_{job['id']}.mp4"
                    if job["engine"] == "veo":
                        self._run_veo_job(job, dest)
                    else:
                        self._update_job(job["id"], detail="Đang render video bằng FFmpeg…")
                        video_tools.render_promo_clip(
                            prompt=job["prompt"],
                            destination=dest,
                            aspect=job["aspect"],
                            duration=job["duration"],
                            resolution=job["resolution"],
                            source_media=job.get("source_media") or None,
                        )
                    thumb = video_tools.extract_thumbnail(dest, self.root / "thumbs" / f"batch_{job['id']}.jpg", at_second=0.5)
                    self._update_job(
                        job["id"],
                        status="done",
                        detail="Hoàn tất",
                        output_path=str(dest),
                        thumb_path=str(thumb) if thumb else "",
                    )
                except Exception as err:
                    self._update_job(job["id"], status="error", detail=str(err)[:260])
        finally:
            with self.lock:
                self.running = False

    def _run_veo_job(self, job: dict, dest: Path):
        key = str(self.api_key_getter() or "").strip()
        if not key:
            raise ValueError("Thiếu Google API Key cho Veo 3.")
        model_id = VEO_MODELS.get(job["model"], VEO_MODELS["Veo 3.1 - Fast"])
        aspect = job["aspect"] if job["aspect"] in ("16:9", "9:16") else "9:16"
        self._update_job(job["id"], detail=f"Đang gửi prompt tới {job['model']}…")
        body = {"instances": [{"prompt": job["prompt"]}], "parameters": {"aspectRatio": aspect, "sampleCount": 1}}
        res = json.loads(veo_request("POST", VEO_BASE + "models/" + model_id + ":predictLongRunning", key, body))
        op_name = str(res.get("name") or "")
        if not OPERATION_RE.fullmatch(op_name):
            raise ValueError("Google Veo API chưa trả mã tác vụ hợp lệ.")
        self._update_job(job["id"], detail="Google Veo đang tạo video…")
        deadline = time.time() + 1200
        while time.time() < deadline:
            if self._stop.is_set():
                raise ValueError("Đã dừng theo yêu cầu người dùng.")
            time.sleep(8)
            polled = json.loads(veo_request("GET", VEO_BASE + op_name, key))
            if not polled.get("done"):
                continue
            if polled.get("error"):
                raise ValueError(str((polled["error"] or {}).get("message") or "Google Veo báo lỗi."))
            samples = ((polled.get("response") or {}).get("generateVideoResponse") or {}).get("generatedSamples") or []
            if not samples:
                raise ValueError("Veo API không trả về video (có thể bị lọc nội dung).")
            uri = (samples[0].get("video") or {}).get("uri", "")
            self._update_job(job["id"], detail="Đang tải file MP4 từ Google…")
            data = veo_request("GET", uri, key)
            tmp = dest.with_suffix(".part.mp4")
            tmp.write_bytes(data)
            if not video_tools.valid_mp4(tmp):
                tmp.unlink(missing_ok=True)
                raise ValueError("File tải từ Veo không phải MP4 hợp lệ.")
            os.replace(tmp, dest)
            return
        raise ValueError("Quá thời gian chờ tạo video từ Veo (20 phút).")

    def done_video_paths(self) -> list[str]:
        return [
            j["output_path"]
            for j in self.list_jobs()
            if j.get("status") == "done" and j.get("output_path") and Path(j["output_path"]).is_file()
        ]

    def stitch_done(self, destination: str | Path | None = None, aspect: str = "", resolution: str = "") -> Path:
        files = self.done_video_paths()
        if len(files) < 2:
            raise ValueError("Cần ít nhất 2 video đã hoàn thành trong hàng đợi để ghép.")
        out_dir = Path(self.output_dir_getter())
        dest = Path(destination) if destination else out_dir / f"merged_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
        return video_tools.stitch(files, dest, aspect=aspect, resolution=resolution)
