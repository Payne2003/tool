"""Nhập kỹ năng an toàn (thư mục / .zip) và đồng bộ có bảo vệ sang Claude Code & Codex.

Đồng bộ có bảo vệ (từ kiến trúc hanamedia):
- Ghi SHA-256 của mỗi bản sao trong <workspace>/skillcenter/sync.json.
- Nếu bản sao đích đã bị người dùng sửa tay (khác hash lúc tool chép), KHÔNG ghi đè im lặng mà báo trạng thái "conflict".
- Hỗ trợ force=True (sao lưu bản sửa tay vào backups/ trước khi ghi đè).
"""
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath

IGNORE = {".git", "__pycache__", "node_modules", ".DS_Store"}
TEXT_TYPES = {".md", ".txt", ".json", ".yaml", ".yml", ".py", ".sh", ".ps1", ".csv", ".toml"}
ALLOWED = TEXT_TYPES | {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".pdf"}
MAX_FILES = 300
MAX_TOTAL = 25_000_000
MAX_FILE = 8_000_000
MAX_RATIO = 100


class SkillInstallError(ValueError):
    pass


def tree_hash(folder: Path) -> str:
    h = hashlib.sha256()
    folder = Path(folder)
    if not folder.is_dir():
        return ""
    for path in sorted(folder.rglob("*")):
        rel = path.relative_to(folder)
        if any(part in IGNORE for part in rel.parts) or path.suffix == ".pyc" or path.is_dir():
            continue
        h.update(rel.as_posix().encode("utf-8"))
        h.update(b"\0")
        try:
            h.update(path.read_bytes())
        except OSError:
            continue
        h.update(b"\0")
    return h.hexdigest()


def _check_member(info: zipfile.ZipInfo) -> str | None:
    name = info.filename.replace("\\", "/")
    path = PurePosixPath(name)
    if name.startswith("/") or (len(name) > 1 and name[1] == ":") or ".." in path.parts:
        raise SkillInstallError(f"Đường dẫn không an toàn trong zip: {name}")
    mode = info.external_attr >> 16
    if stat.S_ISLNK(mode):
        raise SkillInstallError(f"Zip chứa symlink không được phép: {name}")
    if info.is_dir():
        return None
    if info.file_size > MAX_FILE:
        raise SkillInstallError(f"File quá lớn trong zip: {name}")
    if info.compress_size and info.file_size / max(info.compress_size, 1) > MAX_RATIO:
        raise SkillInstallError(f"Tỉ lệ nén bất thường (nghi zip bomb): {name}")
    return name


def safe_extract(zip_path: Path, dest: Path) -> Path:
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    try:
        archive = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as error:
        raise SkillInstallError(f"Không mở được file zip: {error}") from None
    with archive:
        members = archive.infolist()
        if len(members) > MAX_FILES:
            raise SkillInstallError(f"Zip có quá nhiều file ({len(members)} > {MAX_FILES}).")
        if sum(m.file_size for m in members) > MAX_TOTAL:
            raise SkillInstallError("Zip giải nén vượt giới hạn dung lượng.")
        for info in members:
            name = _check_member(info)
            if name is None:
                continue
            target = (dest / name).resolve()
            if not target.is_relative_to(root):
                raise SkillInstallError(f"Đường dẫn không an toàn trong zip: {name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, open(target, "wb") as out:
                written = 0
                while True:
                    chunk = src.read(65536)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > MAX_FILE:
                        raise SkillInstallError(f"File quá lớn trong zip: {name}")
                    out.write(chunk)
    return dest


def validate_skill_folder(folder: Path) -> list[str]:
    folder = Path(folder)
    errors = []
    if not (folder / "SKILL.md").is_file():
        errors.append("Thiếu file SKILL.md.")
    count, total = 0, 0
    for path in folder.rglob("*"):
        rel = path.relative_to(folder)
        if any(part in IGNORE for part in rel.parts):
            continue
        if path.is_symlink():
            errors.append(f"Không chấp nhận symlink: {rel.as_posix()}")
            continue
        if path.is_dir():
            continue
        count += 1
        size = path.stat().st_size
        total += size
        if path.suffix.lower() not in ALLOWED:
            errors.append(f"Loại file không được phép: {rel.as_posix()}")
        if size > MAX_FILE:
            errors.append(f"File quá lớn: {rel.as_posix()}")
    if count > MAX_FILES or total > MAX_TOTAL:
        errors.append("Thư mục kỹ năng vượt giới hạn dung lượng/số file.")
    return errors


def collect_skills(source: str | Path) -> tuple[Path | None, list[Path]]:
    src = Path(source)
    if not src.exists():
        raise SkillInstallError("Không tìm thấy đường dẫn kỹ năng.")
    temp = None
    root = src
    if src.is_file():
        if src.suffix.lower() != ".zip":
            raise SkillInstallError("Chỉ hỗ trợ nhập từ thư mục hoặc file .zip.")
        temp = Path(tempfile.mkdtemp(prefix="hanaflow-skill-"))
        safe_extract(src, temp)
        root = temp
    found = []
    if (root / "SKILL.md").is_file():
        found = [root]
    else:
        for skill_md in sorted(root.rglob("SKILL.md")):
            if any(part in IGNORE for part in skill_md.relative_to(root).parts):
                continue
            found.append(skill_md.parent)
    if not found:
        if temp:
            shutil.rmtree(temp, ignore_errors=True)
        raise SkillInstallError("Không tìm thấy file SKILL.md trong nguồn nhập.")
    return temp, found


def safe_skill_name(folder: Path, fallback: str = "skill") -> str:
    raw = folder.name if folder.name not in ("", ".") else fallback
    cleaned = re.sub(r"[^a-z0-9_-]+", "-", raw.lower()).strip("-_")[:60]
    return cleaned or "skill"


def _load_sync_db(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_sync_db(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def sync_skills(
    skills: list[Path],
    targets: list[tuple[str, Path]],
    sync_file: Path,
    backup_dir: Path,
    slug: str,
    force: bool = False,
) -> list[dict]:
    """Đồng bộ danh sách thư mục skill tới các thư mục đích (.claude/skills, .agents/skills, ~/.codex/skills)."""
    db = _load_sync_db(sync_file)
    report: list[dict] = []
    for src in skills:
        src_hash = tree_hash(src)
        for target_name, base_dir in targets:
            dest = base_dir / src.name
            key = f"{target_name}:{src.name}"
            prev_hash = (db.get(key) or {}).get("hash", "")
            if dest.exists():
                dest_hash = tree_hash(dest)
                if dest_hash == src_hash:
                    db[key] = {"hash": src_hash, "slug": slug, "updated": int(time.time())}
                    report.append({"skill": src.name, "target": target_name, "status": "unchanged", "path": str(dest)})
                    continue
                if prev_hash and dest_hash != prev_hash and not force:
                    report.append({"skill": src.name, "target": target_name, "status": "conflict", "path": str(dest)})
                    continue
                if not prev_hash and not force:
                    report.append({"skill": src.name, "target": target_name, "status": "conflict", "path": str(dest)})
                    continue
                if force:
                    snap = backup_dir / f"{src.name}-{target_name}-{int(time.time())}"
                    snap.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copytree(dest, snap, ignore=shutil.ignore_patterns(*IGNORE, "*.pyc"))
                shutil.rmtree(dest)
            base_dir.mkdir(parents=True, exist_ok=True)
            shutil.copytree(src, dest, ignore=shutil.ignore_patterns(*IGNORE, "*.pyc"))
            db[key] = {"hash": src_hash, "slug": slug, "updated": int(time.time())}
            report.append({"skill": src.name, "target": target_name, "status": "copied", "path": str(dest)})
    _save_sync_db(sync_file, db)
    return report
