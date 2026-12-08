"""Tìm, kiểm tra môi trường và điều khiển Claude Code / Codex CLI (clone gọn từ hanamedia).

Không đọc hay lưu mật khẩu / token: người dùng tự đăng nhập trực tiếp trong cửa sổ terminal chính thức.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
WINDOWS = os.name == "nt"

MODEL_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:\[\]/-]{0,79}")
MODEL_PRESETS = {
    "claude": ["", "sonnet", "opus", "haiku"],
    "codex": ["", "o3", "o4-mini", "gpt-5"],
}


def _models_file(home: Path) -> Path:
    return Path(home) / "skillcenter" / "models.json"


def models(home: Path) -> dict[str, str]:
    try:
        data = json.loads(_models_file(home).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    return {
        e: (str(data.get(e) or "") if MODEL_PATTERN.fullmatch(str(data.get(e) or "")) else "")
        for e in ("claude", "codex")
    }


def save_models(home: Path, values: dict) -> dict[str, str]:
    current = models(home)
    for engine in ("claude", "codex"):
        if engine not in (values or {}):
            continue
        value = str(values.get(engine) or "").strip()
        if value and not MODEL_PATTERN.fullmatch(value):
            raise ValueError(f"Tên model {'Claude Code' if engine == 'claude' else 'Codex'} không hợp lệ.")
        current[engine] = value
    path = _models_file(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    return current


def model_for(engine: str, home: Path | None) -> str:
    """Ưu tiên HANAFLOW_MODEL > HANAMEDIA_MODEL > models.json > mặc định CLI."""
    for env_key in ("HANAFLOW_MODEL", "HANAMEDIA_MODEL"):
        env = os.environ.get(env_key, "").strip()
        if env:
            return env
    return models(home).get(engine, "") if home else ""


def _home() -> Path:
    return Path(os.environ.get("USERPROFILE") or os.environ.get("HOME") or Path.home())


def candidates(name: str) -> list[Path]:
    """Các vị trí phổ biến của claude / codex ngoài PATH hệ thống."""
    home = _home()
    out: list[Path] = []
    if WINDOWS:
        appdata, local = os.environ.get("APPDATA", ""), os.environ.get("LOCALAPPDATA", "")
        if name == "claude":
            out += [
                home / ".local" / "bin" / "claude.exe",
                Path(appdata) / "npm" / "claude.cmd",
                Path(local) / "AnthropicClaude" / "claude.exe",
            ]
        else:
            out += [Path(appdata) / "npm" / "codex.cmd"]
            found = glob.glob(str(Path(local) / "OpenAI" / "Codex" / "bin" / "**" / "codex.exe"), recursive=True)
            out += sorted((Path(p) for p in found), key=lambda p: p.stat().st_mtime, reverse=True)
    else:
        out += [
            home / ".local" / "bin" / name,
            home / ".claude" / "local" / name,
            home / ".npm-global" / "bin" / name,
            Path("/opt/homebrew/bin") / name,
            Path("/usr/local/bin") / name,
        ]
        if name == "codex":
            out += [
                Path("/Applications/Codex.app/Contents/Resources/codex"),
                Path("/Applications/Codex.app/Contents/Resources/bin/codex"),
            ]
    return out


def find(name: str, which=shutil.which) -> str | None:
    if name not in ("claude", "codex"):
        return None
    found = which(name)
    if found:
        return found
    for path in candidates(name):
        try:
            if path.is_file() and (WINDOWS or os.access(path, os.X_OK)):
                return str(path)
        except OSError:
            continue
    return None


def find_python(which=shutil.which) -> str | None:
    for name in (("py", "python", "python3") if WINDOWS else ("python3", "python")):
        path = which(name)
        if path and "WindowsApps" not in path:
            return path
    return None


def _version(args: list[str], run=subprocess.run) -> str:
    try:
        result = run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            stdin=subprocess.DEVNULL,
            creationflags=FLAGS,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    if result.returncode != 0:
        return ""
    lines = (result.stdout or result.stderr or "").strip().splitlines()
    return lines[0][:80] if lines else ""


def logged_in(name: str, path: str, run=subprocess.run) -> bool | None:
    args = [path, "auth", "status"] if name == "claude" else [path, "login", "status"]
    try:
        result = run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            stdin=subprocess.DEVNULL,
            creationflags=FLAGS,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    text = (result.stdout + result.stderr).lower()
    if any(k in text for k in ("unknown command", "unrecognized", "unexpected argument")):
        return None
    if result.returncode != 0:
        return False
    return not any(
        word in text
        for word in (
            "not logged in",
            "not signed in",
            "logged out",
            '"loggedin": false',
            "no credentials",
            "please log in",
            "please login",
        )
    )


def status(which=shutil.which, run=subprocess.run, check_login: bool = True) -> dict:
    out = {"python": bool(find_python(which)), "engines": {}}
    for name in ("claude", "codex"):
        path = find(name, which)
        out["engines"][name] = {
            "found": bool(path),
            "path": path or "",
            "version": _version([path, "--version"], run) if path else "",
            "login": logged_in(name, path, run) if path and check_login else None,
        }
    return out


def environment(which=shutil.which, run=subprocess.run, check_login: bool = True) -> dict:
    """Kiểm tra tổng thể môi trường CLI: Python, Node, Git, FFmpeg, Claude Code, Codex."""
    checks = []

    def add(key, name, found, version="", required=False, fix="", note="", login=None):
        checks.append(
            {
                "key": key,
                "name": name,
                "ok": bool(found),
                "version": version or "",
                "required": required,
                "install": fix,
                "note": note,
                "login": login,
            }
        )

    py = find_python(which)
    add("python", "Python", py, _version([py, "--version"], run) if py else "", True, "python", "Nền tảng chạy tool & script.")
    node = which("node")
    add("node", "Node.js", node, _version([node, "--version"], run) if node else "", False, "node", "Cần để cài Codex CLI qua npm.")
    git = which("git")
    add("git", "Git", git, _version([git, "--version"], run) if git else "", False, "git", "Hỗ trợ quản lý thay đổi với Codex.")
    try:
        from . import video_tools
        ffmpeg = video_tools.ffmpeg()
    except Exception:
        ffmpeg = which("ffmpeg")
    add("ffmpeg", "FFmpeg", ffmpeg, _version([ffmpeg, "-version"], run) if ffmpeg else "", False, "ffmpeg", "Tích hợp sẵn: tạo video hàng loạt & Auto Edit.")

    eng = status(which, run, check_login)["engines"]
    for key, label in (("claude", "Claude Code CLI"), ("codex", "Codex CLI")):
        info = eng[key]
        lg = info["login"]
        note = (
            "Chưa đăng nhập — bấm Đăng nhập."
            if lg is False
            else "Đã sẵn sàng."
            if lg
            else "Đã cài (chưa xác minh phiên đăng nhập)."
            if info["found"]
            else "Chưa cài trên máy."
        )
        add(key, label, info["found"], info["version"], False, key, note, login=lg)

    ready = bool(py) and any(eng[k]["found"] for k in ("claude", "codex"))
    return {"checks": checks, "engines": eng, "ready": ready}


def pick(prefer: str = "auto", which=shutil.which) -> str | None:
    order = [prefer] if prefer in ("claude", "codex") else ["claude", "codex"]
    for env_key in ("HANAFLOW_ENGINE", "HANAMEDIA_ENGINE"):
        env = os.environ.get(env_key, "").strip().lower()
        if prefer not in ("claude", "codex") and env in ("claude", "codex"):
            order = [env, "codex" if env == "claude" else "claude"]
            break
    for name in order:
        if find(name, which):
            return name
    return None


INSTALL = {
    "claude": {
        "nt": 'powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://claude.ai/install.ps1 | iex"',
        "posix": "curl -fsSL https://claude.ai/install.sh | bash",
    },
    "codex": {"nt": "npm install -g @openai/codex", "posix": "npm install -g @openai/codex"},
    "python": {
        "nt": "winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements",
        "posix": "echo 'Cài Python 3.12+ từ https://python.org'",
    },
    "node": {
        "nt": "winget install -e --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements",
        "posix": "echo 'Cài Node.js LTS từ https://nodejs.org'",
    },
    "git": {
        "nt": "winget install -e --id Git.Git --accept-source-agreements --accept-package-agreements",
        "posix": "echo 'Cài Git từ https://git-scm.com'",
    },
    "ffmpeg": {
        "nt": "winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements",
        "posix": "echo 'Cài FFmpeg: sudo apt install ffmpeg hoặc brew install ffmpeg'",
    },
}


def open_terminal(command: str, title: str = "HanaFlow CLI"):
    if WINDOWS:
        subprocess.Popen(f'start "{title}" cmd /k {command}', shell=True)
    elif sys.platform == "darwin":
        script = command.replace("\\", "\\\\").replace('"', '\\"')
        subprocess.Popen(
            [
                "osascript",
                "-e",
                f'tell application "Terminal" to do script "{script}"',
                "-e",
                'tell application "Terminal" to activate',
            ]
        )
    else:
        for term in ("x-terminal-emulator", "gnome-terminal", "konsole", "xterm"):
            if shutil.which(term):
                subprocess.Popen([term, "-e", "bash", "-lc", command + "; exec bash"])
                return
        raise OSError("Không mở được cửa sổ terminal. Chạy trực tiếp lệnh: " + command)


def install(what: str):
    if what not in INSTALL:
        raise ValueError("Không có gói cài đặt này.")
    open_terminal(INSTALL[what]["nt" if WINDOWS else "posix"], f"HanaFlow - Cài {what}")


def login(name: str):
    path = find(name)
    if not path:
        raise ValueError(f"Máy chưa cài {'Claude Code' if name == 'claude' else 'Codex'}. Bấm Cài đặt trước.")
    quoted = f'"{path}"' if " " in path else path
    open_terminal(f"{quoted} auth login" if name == "claude" else f"{quoted} login", f"HanaFlow - Đăng nhập {name}")
