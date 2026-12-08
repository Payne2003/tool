"""Quản lý Workflow, Skill và thực thi Claude Code / Codex CLI (clone gọn & tương thích hanamedia).

Cấu trúc thư mục làm việc (<workspace>, mặc định ~/HanaFlow):
  input/               video đầu vào (nếu chạy từ video)
  input-done/          video cũ đã lưu trữ
  output/<ten>/        kết quả AI tạo ra (JSON, MD, TXT)
  output/_status/      tiến độ từng workflow (<slug>.json)
  workflows/<slug>/    workflow.json, skills/<name>/SKILL.md, requests.md, CHANGELOG.md, runs/*.log
  .claude/skills/      kỹ năng đồng bộ cho Claude Code CLI
  .agents/skills/      kỹ năng đồng bộ cho Codex CLI
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
import unicodedata
from pathlib import Path
from typing import Callable

from . import agent_cli, builtin_workflows, skill_sync

SLOTS = ("conductor", "analyst", "writer")
SLOT_NAMES = {"conductor": "Master Agent", "analyst": "Agent Phân tích", "writer": "Agent Viết prompt"}
VIDEO_TYPES = (".mp4", ".mov", ".mkv", ".webm")
MAX_REQUEST = 6000

CLAUDE_TOOLS = ",".join(
    ["Read", "Write", "Edit", "MultiEdit", "Glob", "Grep", "Skill", "TodoWrite"]
    + [
        f"Bash({cmd}:*)"
        for cmd in (
            "python", "python3", "py", "ffmpeg", "ffprobe",
            "ls", "dir", "mkdir", "cp", "copy", "mv", "move",
            "cat", "type", "head", "tail", "wc", "find", "pwd", "echo", "cd",
        )
    ]
)


class WorkflowError(ValueError):
    pass


def slugify(text: str) -> str:
    text = str(text or "").replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:40] or "workflow"


def clean(text, limit: int = 400) -> str:
    return re.sub(r"[\x00-\x08\x0b-\x1f]", "", str(text or "")).strip()[:limit]


def short_name(filename: str) -> str:
    stem = Path(str(filename)).stem.replace("đ", "d").replace("Đ", "D")
    stem = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode("ascii").lower()
    stem = re.sub(r"\s+", "-", stem.strip())
    stem = re.sub(r"[^a-z0-9._-]", "", stem).strip(".-_")
    return stem[:80] or "project"


def _short(value, limit: int = 160) -> str:
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _name(path) -> str:
    return Path(str(path or "")).name or str(path or "")


def describe_command(command) -> str:
    text = " ".join(command) if isinstance(command, list) else str(command or "")
    low = text.lower()
    files = re.findall(r"[\w\-. ]+\.(?:json|md|txt|mp4|mov|jpg|jpeg|png|wav|mp3|py|srt)", text, re.I)
    target = f" «{_short(files[0].strip(), 60)}»" if files else ""
    if "ffmpeg" in low or "ffprobe" in low:
        return "Xử lý video / âm thanh" + target
    if re.search(r"\bpython(3|w)?(\.exe)?\b|\.py\b", low):
        return "Chạy công cụ Python" + target
    if any(k in low for k in ("set-content", "out-file", "writealltext", " > ", ">>", "mkdir", "cp ", "mv ")):
        return "Ghi / sắp xếp file" + target
    if any(k in low for k in ("get-content", "cat ", "type ", "head ", "tail ", "rg ", "grep ", "ls ", "dir ", "find ")):
        return "Đọc / tìm file" + target
    return "Chạy lệnh hệ thống" + target


TOOL_NAMES = {
    "Read": "Đọc file",
    "Write": "Ghi file",
    "Edit": "Sửa file",
    "MultiEdit": "Sửa file",
    "Glob": "Tìm file",
    "Grep": "Tìm trong file",
    "LS": "Xem thư mục",
    "Skill": "Dùng kỹ năng",
    "TodoWrite": "Cập nhật kế hoạch",
    "WebFetch": "Đọc trang web",
    "WebSearch": "Tìm trên mạng",
    "Task": "Giao việc cho agent phụ",
}


def describe_tool(name: str, data) -> str:
    data = data if isinstance(data, dict) else {}
    if name == "Bash":
        return describe_command(data.get("command"))
    label = TOOL_NAMES.get(name, f"Dùng công cụ {name}")
    detail = (
        data.get("skill")
        or _name(data.get("file_path") or data.get("path") or "")
        or data.get("pattern")
        or data.get("description")
        or ""
    )
    return label + (f" «{_short(detail, 60)}»" if detail else "")


def stream_line(line: str) -> str | None:
    """Dịch một dòng stream-json của Claude Code sang nhật ký tiếng Việt dễ đọc."""
    line = line.strip()
    if not line:
        return None
    try:
        event = json.loads(line)
    except ValueError:
        return line
    if not isinstance(event, dict):
        return None
    kind = event.get("type")
    if kind == "system" and event.get("subtype") == "init":
        return f"▶ Claude Code bắt đầu · model {event.get('model', '?')}"
    if kind == "assistant":
        out = []
        for part in (event.get("message") or {}).get("content") or []:
            if part.get("type") == "text" and part.get("text", "").strip():
                out.append("💬 " + _short(part["text"], 600))
            elif part.get("type") == "tool_use":
                out.append("  • " + describe_tool(part.get("name"), part.get("input")))
        return "\n".join(out) or None
    if kind == "user":
        for part in (event.get("message") or {}).get("content") or []:
            if isinstance(part, dict) and part.get("type") == "tool_result" and part.get("is_error"):
                content = part.get("content")
                if isinstance(content, list):
                    content = " ".join(str(c.get("text", "")) for c in content if isinstance(c, dict))
                return f"    ✕ Bước này lỗi: {_short(content, 200)}"
        return None
    if kind == "result":
        head = "✕ DỪNG VÌ LỖI" if event.get("is_error") else "✓ HOÀN TẤT"
        return f"\n{head}: {_short(event.get('result') or event.get('subtype'), 1500)}"
    return None


def codex_line(line: str) -> str | None:
    """Dịch một sự kiện JSON của `codex exec --json` sang nhật ký tiếng Việt dễ đọc."""
    line = line.strip()
    if not line:
        return None
    try:
        event = json.loads(line)
    except ValueError:
        return line if not line.startswith(("{", "[")) else None
    if not isinstance(event, dict):
        return None
    kind = event.get("type")
    item = event.get("item") if isinstance(event.get("item"), dict) else {}
    itype = item.get("type") or item.get("item_type")
    if kind == "thread.started":
        return "▶ Codex bắt đầu làm việc"
    if kind == "item.started" and itype == "command_execution":
        return "  • " + describe_command(item.get("command"))
    if kind == "item.completed":
        if itype in ("agent_message", "assistant_message"):
            text = item.get("text") or ""
            return "💬 " + _short(text, 600) if text.strip() else None
        if itype == "command_execution":
            code = item.get("exit_code")
            return f"    ✕ Lệnh lỗi (mã {code}), Codex sẽ thử cách khác" if code not in (0, None) else None
        if itype == "file_change":
            changes = item.get("changes") or []
            names = ", ".join(_name(c.get("path")) for c in changes if isinstance(c, dict))[:200]
            return f"  • Ghi / sửa file «{names}»" if names else "  • Ghi / sửa file"
        if itype == "error":
            return f"    ✕ {_short(item.get('message'), 300)}"
        return None
    if kind == "turn.completed":
        return "\n✓ HOÀN TẤT lượt làm việc."
    if kind in ("turn.failed", "error"):
        error = event.get("error") if isinstance(event.get("error"), dict) else {}
        return f"\n✕ DỪNG VÌ LỖI: {_short(error.get('message') or event.get('message'), 600)}"
    return None


def run_env() -> dict[str, str]:
    env = dict(os.environ)
    try:
        from . import video_tools
        ff = video_tools.ffmpeg()
        env["HANAFLOW_FFMPEG"] = ff
        folder = str(Path(ff).parent)
        env["PATH"] = folder + os.pathsep + env.get("PATH", "")
    except Exception:
        pass
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env


class WorkflowManager:
    def __init__(self, workspace_getter: Callable[[], Path]):
        self.workspace_getter = workspace_getter
        self.lock = threading.Lock()
        self.runs: dict[str, dict] = {}
        self.last_sync: list[dict] = []

    @property
    def home(self) -> Path:
        return Path(self.workspace_getter())

    @property
    def root(self) -> Path:
        return self.home / "workflows"

    def ensure_workspace(self) -> Path:
        root = self.home
        for sub in ("input", "output", "output/_status", "workflows"):
            (root / sub).mkdir(parents=True, exist_ok=True)
        agents_md = root / "AGENTS.md"
        if not agents_md.exists():
            agents_md.write_text(
                "# Thư mục HanaFlow Studio\n\n"
                "- Video đầu vào (nếu có) nằm trong `input/`.\n"
                "- Mọi file kết quả (kịch bản `.md`, prompt `.txt`, JSON `hanaflow_*.json` / `hanamedia_*.json`) "
                "lưu vào `output/<ten-du-an>/`.\n"
                "- Cập nhật tiến độ tại `output/_status/<slug>.json`.\n",
                encoding="utf-8",
                newline="\n",
            )
        return root

    def ensure_defaults(self):
        self.ensure_workspace()
        for slug, spec in builtin_workflows.BUILTINS.items():
            wf_dir = self.root / slug
            if not (wf_dir / "workflow.json").is_file():
                meta = {k: v for k, v in spec.items() if k != "skills"}
                self._write_json(wf_dir / "workflow.json", meta)
            for rel, content in spec.get("skills", {}).items():
                target = wf_dir / "skills" / rel
                if not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(content, encoding="utf-8", newline="\n")

    @staticmethod
    def _write_json(path: Path, data: dict):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)

    @staticmethod
    def _read_tail(path: Path, limit: int = 8000) -> str:
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        return text[-limit:]

    def folder(self, slug: str) -> Path:
        if not re.fullmatch(r"[a-z0-9-]{1,40}", str(slug or "")):
            raise WorkflowError("Mã workflow không hợp lệ.")
        path = self.root / slug
        if not (path / "workflow.json").is_file():
            if slug in builtin_workflows.BUILTINS:
                self.ensure_defaults()
            else:
                raise WorkflowError(f"Không tìm thấy workflow «{slug}».")
        return path

    def load(self, slug: str) -> dict:
        path = self.folder(slug)
        try:
            data = json.loads((path / "workflow.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        agents = data.get("agents") if isinstance(data.get("agents"), dict) else {}
        data["agents"] = {
            s: {
                "name": clean((agents.get(s) or {}).get("name"), 40) or SLOT_NAMES[s],
                "role": clean((agents.get(s) or {}).get("role"), 60),
                "skill": clean((agents.get(s) or {}).get("skill"), 80),
            }
            for s in SLOTS
        }
        data["slug"] = slug
        data["name"] = clean(data.get("name"), 60) or slug
        data["builtin"] = bool(data.get("builtin")) or slug in builtin_workflows.BUILTINS
        data["command"] = clean(data.get("command"), 300)
        data["description"] = clean(data.get("description"), 400)
        data["skills"] = self.skills(slug)
        data["requests"] = self.requests(slug)
        data["changelog"] = self._read_tail(path / "CHANGELOG.md", 4000)
        return data

    def list(self) -> list[dict]:
        self.ensure_defaults()
        items = []
        for path in sorted(self.root.iterdir()) if self.root.is_dir() else []:
            if (path / "workflow.json").is_file():
                try:
                    items.append(self.load(path.name))
                except WorkflowError:
                    continue
        order_map = {"product-promo": 0, "short-story": 1, "wildlife": 2}
        items.sort(key=lambda w: (order_map.get(w["slug"], 9), w["name"].lower()))
        return items

    def save(self, data: dict) -> dict:
        self.ensure_defaults()
        name = clean(data.get("name"), 60)
        if not name:
            raise WorkflowError("Vui lòng đặt tên workflow.")
        slug = clean(data.get("slug"), 40) or slugify(name)
        if not data.get("slug"):
            base, n = slug, 2
            while (self.root / slug).exists():
                slug, n = f"{base}-{n}", n + 1
        path = self.root / slug
        current = {}
        if (path / "workflow.json").is_file():
            try:
                current = json.loads((path / "workflow.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                current = {}
        agents = data.get("agents") if isinstance(data.get("agents"), dict) else current.get("agents", {})
        record = {
            "name": name,
            "builtin": bool(current.get("builtin")) or slug in builtin_workflows.BUILTINS,
            "command": clean(data.get("command", current.get("command")), 300),
            "description": clean(data.get("description", current.get("description")), 400),
            "agents": {
                s: {k: clean((agents.get(s) or {}).get(k), 80) for k in ("name", "role", "skill")}
                for s in SLOTS
            },
            "updated": int(time.time()),
        }
        (path / "skills").mkdir(parents=True, exist_ok=True)
        self._write_json(path / "workflow.json", record)
        if not list((path / "skills").glob("*/SKILL.md")):
            default_skill = path / "skills" / slug / "SKILL.md"
            default_skill.parent.mkdir(parents=True, exist_ok=True)
            default_skill.write_text(
                f"---\nname: {slug}\ndescription: {record['description'] or record['name']}\n---\n\n"
                f"# {record['name']}\n\n"
                f"- Thực hiện nhiệm vụ theo yêu cầu đầu vào.\n"
                f"- Lưu kết quả vào `output/<ten-du-an>/`.\n",
                encoding="utf-8",
                newline="\n",
            )
        return self.load(slug)

    def delete(self, slug: str):
        path = self.folder(slug)
        if slug in builtin_workflows.BUILTINS:
            raise WorkflowError("Không thể xóa workflow mặc định.")
        if self.running(slug):
            raise WorkflowError("Workflow đang chạy, hãy dừng trước khi xóa.")
        trash = self.home / "workflows-deleted" / f"{slug}-{int(time.time())}"
        trash.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(trash))

    # ---- Skills ----
    def skills(self, slug: str) -> list[dict]:
        base = self.root / slug / "skills"
        out = []
        for skill_md in sorted(base.glob("*/SKILL.md")) if base.is_dir() else []:
            text = skill_md.read_text(encoding="utf-8", errors="replace")
            match = re.search(r'^description:\s*"?(.*?)"?\s*$', text, re.M)
            out.append(
                {
                    "name": skill_md.parent.name,
                    "description": (match.group(1) if match else "")[:200],
                    "chars": len(text),
                    "updated": int(skill_md.stat().st_mtime),
                    "path": str(skill_md),
                }
            )
        return out

    def read_skill(self, slug: str, name: str) -> str:
        target = self.folder(slug) / "skills" / skill_sync.safe_skill_name(Path(name)) / "SKILL.md"
        if not target.is_file():
            raise WorkflowError(f"Không tìm thấy kỹ năng «{name}».")
        return target.read_text(encoding="utf-8", errors="replace")

    def write_skill(self, slug: str, name: str, content: str) -> Path:
        safe = skill_sync.safe_skill_name(Path(name))
        target = self.folder(slug) / "skills" / safe / "SKILL.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(content or ""), encoding="utf-8", newline="\n")
        return target

    def import_skills(self, slug: str, source: str | Path, overwrite: bool = False) -> list[str]:
        path = self.folder(slug)
        try:
            temp, found = skill_sync.collect_skills(source)
        except skill_sync.SkillInstallError as err:
            raise WorkflowError(str(err)) from None
        names = []
        try:
            for folder in found:
                problems = skill_sync.validate_skill_folder(folder)
                if problems:
                    raise WorkflowError("; ".join(problems[:4]))
                sname = skill_sync.safe_skill_name(folder, Path(str(source)).stem)
                target = path / "skills" / sname
                if target.exists() and skill_sync.tree_hash(target) != skill_sync.tree_hash(folder) and not overwrite:
                    raise WorkflowError(f"Kỹ năng «{sname}» đã tồn tại và khác nội dung. Bật ghi đè nếu muốn thay thế.")
                if target.exists():
                    shutil.rmtree(target)
                shutil.copytree(folder, target, ignore=shutil.ignore_patterns(*skill_sync.IGNORE, "*.pyc"))
                names.append(sname)
        finally:
            if temp:
                shutil.rmtree(temp, ignore_errors=True)
        return names

    def remove_skill(self, slug: str, name: str):
        target = self.folder(slug) / "skills" / skill_sync.safe_skill_name(Path(name))
        if target.is_dir():
            shutil.rmtree(target)

    def sync_targets(self) -> list[tuple[str, Path]]:
        return [
            ("claude", self.home / ".claude" / "skills"),
            ("agents", self.home / ".agents" / "skills"),
            ("codex", Path.home() / ".codex" / "skills"),
        ]

    def sync(self, slug: str, force: bool = False) -> dict:
        path = self.folder(slug)
        skills = [s.parent for s in sorted((path / "skills").glob("*/SKILL.md"))]
        report = skill_sync.sync_skills(
            skills,
            self.sync_targets(),
            self.home / "skillcenter" / "sync.json",
            self.home / "skillcenter" / "backups",
            slug,
            force=force,
        )
        self.last_sync = report
        summary = {"copied": 0, "unchanged": 0, "conflict": 0, "report": report}
        for item in report:
            st = item["status"]
            if st in summary:
                summary[st] += 1
        return summary

    # ---- Requests ----
    def requests(self, slug: str) -> list[str]:
        text = self._read_tail(self.root / slug / "requests.md", 20000)
        return [block.strip() for block in re.split(r"\n(?=## )", text) if block.strip().startswith("## ")]

    def add_request(self, slug: str, text: str, target: str = "") -> list[str]:
        path = self.folder(slug)
        text = clean(text, MAX_REQUEST)
        if not text:
            raise WorkflowError("Nhập nội dung yêu cầu cập nhật kỹ năng.")
        target = clean(target, 80)
        entry = f"## {time.strftime('%Y-%m-%d %H:%M')}" + (f" · kỹ năng: {target}" if target else "") + f"\n{text}\n\n"
        with open(path / "requests.md", "a", encoding="utf-8") as handle:
            handle.write(entry)
        return self.requests(slug)

    def clear_requests(self, slug: str):
        path = self.folder(slug)
        (path / "requests.md").unlink(missing_ok=True)

    # ---- Video input prep ----
    def prepare_video(self, video_path: str | Path) -> dict:
        source = Path(video_path)
        if not source.is_file():
            raise WorkflowError("Không tìm thấy file video đã chọn.")
        if source.suffix.lower() not in VIDEO_TYPES:
            raise WorkflowError("Chỉ hỗ trợ video: " + ", ".join(VIDEO_TYPES))
        root = self.ensure_workspace()
        name = short_name(source.name)
        inp = root / "input"
        # Lưu trữ video cũ sang input-done/
        for old in list(inp.iterdir()):
            if old.is_file() and old.suffix.lower() in VIDEO_TYPES and short_name(old.name) != name:
                done_dir = root / "input-done" / short_name(old.name)
                done_dir.mkdir(parents=True, exist_ok=True)
                shutil.move(str(old), str(done_dir / old.name))
        target = inp / f"{name}{source.suffix.lower()}"
        if not (target.exists() and target.resolve() == source.resolve()):
            shutil.copy2(source, target)
        return {"name": name, "video": str(target), "folder": str(root)}

    # ---- Prompt & CLI building ----
    def build_prompt(self, slug: str, mode: str = "run", topic: str = "", video_name: str = "") -> str:
        data = self.load(slug)
        rel = f"workflows/{slug}"
        roles = "; ".join(
            f"{SLOT_NAMES[s]} = {a['skill'] or '—'} ({a['role'] or a['name']})"
            for s, a in data["agents"].items()
        )
        lines = [
            f"Bạn đang làm việc trong thư mục HanaFlow ({self.home}). Workflow: «{data['name']}».",
            f"Bản gốc kỹ năng nằm ở {rel}/skills/<tên>/SKILL.md. Vai trò: {roles}.",
            "",
            f"BƯỚC 1 — YÊU CẦU CẬP NHẬT SKILL: đọc {rel}/requests.md (nếu có).",
            f"- Sửa đúng phần được yêu cầu trong SKILL.md ở {rel}/skills/, ghi tóm tắt vào {rel}/CHANGELOG.md, "
            f"chuyển mục đã xử lý sang {rel}/requests-done.md.",
            "- Nếu không có requests.md thì bỏ qua bước này.",
            "",
        ]
        if mode == "apply":
            lines.append("BƯỚC 2 — CHỈ cập nhật kỹ năng theo yêu cầu, KHÔNG chạy workflow. Báo cáo ngắn gọn các thay đổi.")
        else:
            lines.append(f"BƯỚC 2 — CHẠY WORKFLOW: {data['command'] or data['name']}.")
            lines.append(f"- Đọc và tuân thủ đầy đủ hướng dẫn trong {rel}/skills/*/SKILL.md.")
            if topic:
                lines.append("- ĐẦU VÀO CHỦ ĐỀ / SẢN PHẨM (KHÔNG cần đọc video input/ trừ khi được chỉ định):")
                lines.append("  " + clean(topic, 2500))
            if video_name:
                lines.append(f"- VIDEO THAM KHẢO: input/{video_name}.* — phân tích đúng video này.")
            elif not topic:
                lines.append("- Nếu có video trong input/ thì phân tích video mới nhất; không thì tạo bản mẫu minh họa cho workflow.")
            lines += [
                "- Lưu toàn bộ kết quả (file .md, .txt, .json) vào thư mục output/<ten-du-an>/ — KHÔNG ghi kết quả vào input/.",
                f"- Cập nhật tiến độ tại output/_status/{slug}.json theo định dạng JSON: "
                '{"step": "<tên bước>", "percent": 0-100, "item": "<tên dự án>", "note": "<tóm tắt ngắn>"}.',
                "- Thực hiện liền mạch tới khi hoàn tất, không hỏi lại giữa chừng.",
            ]
        return "\n".join(lines)

    def build_command(
        self,
        slug: str,
        engine: str,
        mode: str = "run",
        topic: str = "",
        video_name: str = "",
        exe: str | None = None,
    ) -> tuple[list[str], str]:
        if engine not in ("claude", "codex"):
            raise WorkflowError("Chọn engine Claude Code hoặc Codex.")
        if mode not in ("run", "apply"):
            raise WorkflowError("Chế độ chạy chỉ hỗ trợ 'run' hoặc 'apply'.")
        prompt_text = self.build_prompt(slug, mode=mode, topic=topic, video_name=video_name)
        binary = exe or agent_cli.find(engine) or engine
        model = agent_cli.model_for(engine, self.home)
        if engine == "claude":
            args = [
                binary,
                "-p",
                "--permission-mode",
                "acceptEdits",
                "--allowedTools",
                CLAUDE_TOOLS,
                "--output-format",
                "stream-json",
                "--verbose",
            ]
            if model:
                args += ["--model", model]
        else:
            args = [
                binary,
                "exec",
                "--json",
                "-s",
                "workspace-write",
                "--skip-git-repo-check",
                "-C",
                str(self.home),
            ]
            if model:
                args += ["-m", model]
            args.append("-")
        return args, prompt_text

    def running(self, slug: str) -> bool:
        run = self.runs.get(slug)
        return bool(run and run["process"].poll() is None)

    def any_running(self) -> str | None:
        for slug, run in self.runs.items():
            if run["process"].poll() is None:
                return slug
        return None

    def run(
        self,
        slug: str,
        engine: str = "auto",
        mode: str = "run",
        topic: str = "",
        video_path: str | Path | None = None,
        on_line: Callable[[str], None] | None = None,
        on_done: Callable[[int], None] | None = None,
        exe_override: str | None = None,
    ) -> dict:
        chosen = engine if engine in ("claude", "codex") else agent_cli.pick(engine)
        if not chosen:
            raise WorkflowError(
                "Máy chưa cài Claude Code CLI hoặc Codex CLI. Vào tab Cài đặt để cài hoặc chạy `python cli.py status`."
            )
        exe = exe_override or agent_cli.find(chosen)
        if not exe:
            raise WorkflowError(
                f"Máy chưa cài {'Claude Code (lệnh claude)' if chosen == 'claude' else 'Codex CLI (lệnh codex)'}."
            )
        if mode == "apply" and not self.requests(slug):
            raise WorkflowError("Chưa có yêu cầu nào trong requests.md để áp dụng.")

        video_name = ""
        if video_path:
            prepared = self.prepare_video(video_path)
            video_name = prepared["name"]

        with self.lock:
            if self.running(slug):
                raise WorkflowError(f"Workflow «{slug}» đang chạy.")
            path = self.folder(slug)
            self.sync(slug)
            args, prompt_text = self.build_command(slug, chosen, mode=mode, topic=topic, video_name=video_name, exe=exe)

            runs_dir = path / "runs"
            runs_dir.mkdir(exist_ok=True)
            log_path = runs_dir / f"{time.strftime('%Y%m%d-%H%M%S')}-{chosen}-{mode}.log"
            log_handle = open(log_path, "w", encoding="utf-8", errors="replace")
            header = (
                f"# {'Claude Code' if chosen == 'claude' else 'Codex'} · "
                f"{'Cập nhật Skill' if mode == 'apply' else 'Chạy Workflow'} «{slug}» · "
                f"{time.strftime('%H:%M:%S %d/%m/%Y')}\n"
            )
            log_handle.write(header + "\n")
            log_handle.flush()
            if on_line:
                on_line(header)

            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            try:
                process = subprocess.Popen(
                    args,
                    cwd=str(self.home),
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    creationflags=flags,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=run_env(),
                )
            except Exception:
                log_handle.close()
                raise
            try:
                assert process.stdin is not None
                process.stdin.write(prompt_text)
                process.stdin.close()
            except OSError:
                pass

            parser = stream_line if chosen == "claude" else codex_line

            def _pump():
                assert process.stdout is not None
                for raw_line in process.stdout:
                    parsed = parser(raw_line)
                    if parsed is None:
                        continue
                    try:
                        log_handle.write(parsed + "\n")
                        log_handle.flush()
                    except (OSError, ValueError):
                        break
                    if on_line:
                        try:
                            on_line(parsed)
                        except Exception:
                            pass

            pump_thread = threading.Thread(target=_pump, daemon=True)

            def _wait():
                code = process.wait()
                pump_thread.join(timeout=2)
                footer = f"\n# Kết thúc (mã {code}) · {time.strftime('%H:%M:%S')}"
                try:
                    log_handle.write(footer + "\n")
                    log_handle.close()
                except OSError:
                    pass
                if on_line:
                    try:
                        on_line(footer)
                    except Exception:
                        pass
                try:
                    self.sync(slug)
                except (OSError, WorkflowError):
                    pass
                if on_done:
                    try:
                        on_done(code)
                    except Exception:
                        pass

            wait_thread = threading.Thread(target=_wait, daemon=True)
            self.runs[slug] = {
                "process": process,
                "log": log_path,
                "engine": chosen,
                "mode": mode,
                "started": time.time(),
                "handle": log_handle,
                "waiter": wait_thread,
            }
            pump_thread.start()
            wait_thread.start()
        return self.status(slug)

    def wait(self, slug: str, timeout: float | None = None) -> int | None:
        run = self.runs.get(slug)
        if not run:
            return None
        code = run["process"].wait(timeout=timeout)
        waiter = run.get("waiter")
        if waiter:
            waiter.join(timeout=5)
        return code

    def open_chat(self, slug: str, engine: str = "auto", topic: str = ""):
        chosen = engine if engine in ("claude", "codex") else agent_cli.pick(engine)
        if not chosen:
            raise WorkflowError("Máy chưa cài Claude Code hoặc Codex CLI.")
        exe = agent_cli.find(chosen)
        if not exe:
            raise WorkflowError(f"Máy chưa cài {chosen}.")
        self.folder(slug)
        self.sync(slug)
        runs_dir = self.root / slug / "runs"
        runs_dir.mkdir(parents=True, exist_ok=True)
        prompt_file = runs_dir / f"{time.strftime('%Y%m%d-%H%M%S')}-lenh.md"
        prompt_file.write_text(self.build_prompt(slug, "run", topic=topic), encoding="utf-8")
        rel = prompt_file.relative_to(self.home).as_posix()
        short = f"Đọc file {rel} và thực hiện đầy đủ hướng dẫn trong đó, xuất kết quả vào output/."
        model = agent_cli.model_for(chosen, self.home)
        if chosen == "claude":
            args = [exe, "--permission-mode", "acceptEdits", "--allowedTools", CLAUDE_TOOLS]
            if model:
                args += ["--model", model]
        else:
            args = [exe, "-s", "workspace-write", "-a", "on-request", "-C", str(self.home)]
            if model:
                args += ["-m", model]
        args.append(short)
        if agent_cli.WINDOWS:
            subprocess.Popen(
                args,
                cwd=str(self.home),
                env=run_env(),
                creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
            )
        else:
            quote = lambda v: "'" + str(v).replace("'", "'\\''") + "'"
            agent_cli.open_terminal(
                f"cd {quote(self.home)} && " + " ".join(quote(a) for a in args),
                f"HanaFlow - {chosen}",
            )
        return str(prompt_file)

    def stop(self, slug: str) -> dict:
        run = self.runs.get(slug)
        if run and run["process"].poll() is None:
            run["process"].terminate()
        return self.status(slug)

    def status(self, slug: str) -> dict:
        run = self.runs.get(slug)
        info = {"running": False, "engine": "", "mode": "", "log": "", "code": None, "started": None, "log_path": ""}
        if run:
            info.update(
                running=run["process"].poll() is None,
                engine=run["engine"],
                mode=run["mode"],
                code=run["process"].poll(),
                started=run["started"],
                log=self._read_tail(run["log"], 12000),
                log_path=str(run["log"]),
            )
        status_file = self.home / "output" / "_status" / f"{slug}.json"
        try:
            info["progress"] = json.loads(status_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            info["progress"] = None
        return info

    def list_outputs(self, limit: int = 30) -> list[dict]:
        """Liệt kê các thư mục / file kết quả mới nhất trong <workspace>/output/."""
        out_dir = self.home / "output"
        if not out_dir.is_dir():
            return []
        items = []
        for entry in out_dir.iterdir():
            if entry.name.startswith("_") or entry.name.startswith("."):
                continue
            if entry.is_dir():
                files = sorted(
                    [f for f in entry.rglob("*") if f.is_file() and f.suffix.lower() in (".json", ".md", ".txt")],
                    key=lambda p: p.stat().st_mtime,
                    reverse=True,
                )
                mtime = max((f.stat().st_mtime for f in files), default=entry.stat().st_mtime)
                items.append(
                    {
                        "project": entry.name,
                        "path": str(entry),
                        "updated": int(mtime),
                        "files": [{"name": f.name, "path": str(f), "size": f.stat().st_size} for f in files[:12]],
                    }
                )
            elif entry.is_file() and entry.suffix.lower() in (".json", ".md", ".txt"):
                items.append(
                    {
                        "project": entry.stem,
                        "path": str(entry.parent),
                        "updated": int(entry.stat().st_mtime),
                        "files": [{"name": entry.name, "path": str(entry), "size": entry.stat().st_size}],
                    }
                )
        items.sort(key=lambda x: x["updated"], reverse=True)
        return items[:limit]
