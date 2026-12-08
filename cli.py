#!/usr/bin/env python3
"""HanaFlow CLI — Điều khiển ngách quảng bá, workflow & chạy Claude Code / Codex ngay trên terminal.

Chạy thuần bằng thư viện chuẩn Python (không cần PySide6 khi chỉ dùng dòng lệnh).
Ví dụ:
  python cli.py status
  python cli.py niches list
  python cli.py run ugc-san-pham --dry-run
  python cli.py run product-promo --engine claude --topic "Máy ép chậm mini cho gia đình trẻ"
  python cli.py gui
"""
import argparse
import json
import shlex
import sys
import time
from pathlib import Path

from core import agent_cli
from core.settings import SettingsStore
from core.showcase import ACCENTS, ShowcaseStore
from core.version import APP_VERSION
from core.workflows import WorkflowError, WorkflowManager


def _color(text: str, code: str) -> str:
    if not sys.stdout.isatty():
        return text
    return f"\033[{code}m{text}\033[0m"


def _ok(text: str) -> str:
    return _color(text, "32")


def _warn(text: str) -> str:
    return _color(text, "33")


def _err(text: str) -> str:
    return _color(text, "31")


def _bold(text: str) -> str:
    return _color(text, "1")


def _dim(text: str) -> str:
    return _color(text, "2")


def _accent(text: str) -> str:
    return _color(text, "36")


def build_context(data_dir: str | None = None, workspace_dir: str | None = None):
    root = Path(data_dir).expanduser().resolve() if data_dir else None
    settings = SettingsStore(root)
    showcase = ShowcaseStore(root)
    ws_override = Path(workspace_dir).expanduser().resolve() if workspace_dir else None
    workflows = WorkflowManager(lambda: ws_override or settings.workspace())
    return settings, showcase, workflows


def cmd_status(args, settings: SettingsStore, showcase: ShowcaseStore, workflows: WorkflowManager) -> int:
    env = agent_cli.environment(check_login=not args.fast)
    payload = {
        "app": f"{showcase.brand()['name']} {APP_VERSION}",
        "workspace": str(workflows.home),
        "data_dir": str(settings.root),
        "ready": env["ready"],
        "models": agent_cli.models(workflows.home),
        "checks": env["checks"],
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    print(_bold(f"\n✦ {payload['app']} — Trạng thái CLI & Môi trường"))
    print(_dim(f"  Workspace : {payload['workspace']}"))
    print(_dim(f"  Dữ liệu   : {payload['data_dir']}\n"))
    for c in env["checks"]:
        mark = _ok("✓") if c["ok"] else (_err("✕") if c["required"] else _warn("○"))
        ver = f" ({c['version']})" if c["version"] else ""
        print(f"  {mark} {c['name']:<18}{ver}  {_dim(c['note'])}")
    print()
    if env["ready"]:
        print(_ok("  Sẵn sàng chạy workflow qua CLI."))
    else:
        print(_warn("  Chưa thấy Claude Code hoặc Codex CLI. Chạy tab Cài đặt hoặc cài `claude` / `codex`."))
    print()
    return 0


def cmd_niches(args, _settings: SettingsStore, showcase: ShowcaseStore, _workflows: WorkflowManager) -> int:
    action = args.niches_action
    if action == "list":
        niches = showcase.list_niches()
        if args.json:
            print(json.dumps({"brand": showcase.brand(), "niches": niches}, ensure_ascii=False, indent=2))
            return 0
        print(_bold(f"\n✦ Danh sách Ngách Quảng Bá ({len(niches)} ngách)\n"))
        for n in niches:
            star = _ok("★ HERO ") if n["featured"] else "  •    "
            print(f"{star}{_bold(n['name'])}  {_dim('[' + n['id'] + ']')}")
            print(f"       {_accent(n['badge'])} · {n['category']} · workflow: {n['workflow_slug']}")
            print(f"       {n['headline']}")
            if n.get("metric"):
                print(f"       {_dim('Điểm nhấn: ' + n['metric'])}")
            print()
        return 0

    if action == "show":
        niche = showcase.get_niche(args.id)
        if not niche:
            print(_err(f"Không tìm thấy ngách «{args.id}»."), file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(niche, ensure_ascii=False, indent=2))
            return 0
        print(_bold(f"\n✦ {niche['name']}") + (f"  {_ok('[HERO CHÍNH]')}" if niche["featured"] else ""))
        print(f"  ID       : {niche['id']}")
        print(f"  Nhãn     : {niche['badge']}  |  Danh mục: {niche['category']}  |  Màu: {niche['accent']}")
        print(f"  Tiêu đề  : {niche['headline']}")
        print(f"  Mô tả    : {niche['description']}")
        if niche["highlights"]:
            print("  Điểm nổi bật:")
            for h in niche["highlights"]:
                print(f"    ✓ {h}")
        print(f"  Workflow : {niche['workflow_slug']}")
        if niche.get("sample_prompt"):
            print(f"  Prompt mẫu: {niche['sample_prompt']}")
        print()
        return 0

    if action == "add":
        highlights = [h.strip() for h in (args.highlights or "").split("|") if h.strip()]
        saved = showcase.save_niche(
            {
                "id": args.id or "",
                "name": args.name,
                "badge": args.badge,
                "category": args.category,
                "headline": args.headline or args.name,
                "description": args.desc,
                "highlights": highlights,
                "metric": args.metric,
                "cta": args.cta,
                "accent": args.accent,
                "workflow_slug": args.workflow,
                "sample_prompt": args.prompt,
                "featured": args.featured,
            }
        )
        if args.json:
            print(json.dumps(saved, ensure_ascii=False, indent=2))
        else:
            print(_ok(f"✓ Đã lưu ngách «{saved['name']}» (id: {saved['id']})."))
        return 0

    if action == "feature":
        saved = showcase.set_featured(args.id)
        print(_ok(f"★ Đã đưa «{saved['name']}» lên Hero quảng bá chính."))
        return 0

    if action == "delete":
        if not showcase.delete_niche(args.id):
            print(_err(f"Không tìm thấy ngách «{args.id}»."), file=sys.stderr)
            return 1
        print(_ok(f"✓ Đã xóa ngách «{args.id}»."))
        return 0

    return 1


def cmd_workflows(args, _settings: SettingsStore, _showcase: ShowcaseStore, workflows: WorkflowManager) -> int:
    action = args.wf_action
    if action == "list":
        items = workflows.list()
        if args.json:
            print(json.dumps(items, ensure_ascii=False, indent=2))
            return 0
        print(_bold(f"\n◈ Danh sách Workflow ({len(items)})\n"))
        for w in items:
            tag = _dim("[mặc định]") if w["builtin"] else _accent("[tự tạo]")
            skills = ", ".join(s["name"] for s in w["skills"]) or "chưa có skill"
            print(f"  • {_bold(w['name'])}  {_dim('[' + w['slug'] + ']')} {tag}")
            print(f"    {w['description']}")
            print(f"    Skills: {skills}\n")
        return 0

    if action == "create":
        saved = workflows.save({"name": args.name, "command": args.command or "", "description": args.desc or ""})
        print(_ok(f"✓ Đã tạo workflow «{saved['name']}» (slug: {saved['slug']})."))
        return 0

    if action == "sync":
        slugs = [args.slug] if args.slug else [w["slug"] for w in workflows.list()]
        for slug in slugs:
            res = workflows.sync(slug, force=args.force)
            print(
                f"  • {slug}: {_ok(str(res['copied']) + ' mới')}, "
                f"{_dim(str(res['unchanged']) + ' không đổi')}, "
                f"{_warn(str(res['conflict']) + ' xung đột')}"
            )
        return 0

    if action == "import-skill":
        names = workflows.import_skills(args.slug, args.source, overwrite=args.overwrite)
        print(_ok(f"✓ Đã nhập kỹ năng vào «{args.slug}»: {', '.join(names)}"))
        return 0

    return 1


def cmd_run(args, settings: SettingsStore, showcase: ShowcaseStore, workflows: WorkflowManager) -> int:
    workflows.ensure_defaults()
    target = args.target
    niche = showcase.get_niche(target)
    topic = args.topic or ""
    if niche:
        slug = niche["workflow_slug"]
        if not topic:
            topic = niche.get("sample_prompt", "")
        if not args.json:
            print(_accent(f"✦ Khởi chạy từ ngách quảng bá: «{niche['name']}» → workflow «{slug}»"))
    else:
        slug = target

    engine = args.engine or settings.get("engine", "auto") or "auto"
    if engine == "auto":
        picked = agent_cli.pick("auto")
        chosen = picked or ("claude" if args.dry_run else "")
    else:
        chosen = engine

    if args.dry_run:
        engine_for_preview = chosen or "claude"
        video_name = Path(args.video).stem if args.video else ""
        cmd_args, prompt_text = workflows.build_command(
            slug, engine_for_preview, mode=args.mode, topic=topic, video_name=video_name
        )
        if args.json:
            print(
                json.dumps(
                    {
                        "workflow": slug,
                        "niche": niche["id"] if niche else None,
                        "engine": engine_for_preview,
                        "workspace": str(workflows.home),
                        "command": cmd_args,
                        "prompt": prompt_text,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 0
        print(_bold("\n[DRY-RUN] Lệnh CLI sẽ thực thi:"))
        print("  " + " ".join(shlex.quote(a) for a in cmd_args))
        print(_bold("\n[DRY-RUN] Prompt gửi qua stdin:"))
        print(_dim("─" * 60))
        print(prompt_text)
        print(_dim("─" * 60))
        return 0

    if not chosen:
        print(_err("✕ Máy chưa cài Claude Code (`claude`) hoặc Codex CLI (`codex`)."), file=sys.stderr)
        print(_dim("  Kiểm tra lại bằng: python cli.py status"), file=sys.stderr)
        return 2

    def on_line(line: str):
        print(line, flush=True)

    workflows.run(
        slug,
        engine=chosen,
        mode=args.mode,
        topic=topic,
        video_path=args.video,
        on_line=on_line,
    )
    try:
        code = workflows.wait(slug)
    except KeyboardInterrupt:
        print(_warn("\nĐã gửi tín hiệu dừng CLI..."))
        workflows.stop(slug)
        return 130
    return int(code or 0)


def cmd_outputs(args, _settings: SettingsStore, _showcase: ShowcaseStore, workflows: WorkflowManager) -> int:
    items = workflows.list_outputs()
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=2))
        return 0
    if not items:
        print(_dim(f"Chưa có kết quả nào trong {workflows.home / 'output'}."))
        return 0
    print(_bold(f"\n📂 Kết quả trong {workflows.home / 'output'}\n"))
    for it in items:
        stamp = time.strftime("%d/%m %H:%M", time.localtime(it["updated"]))
        print(f"  • {_bold(it['project'])}  {_dim(stamp)}")
        for f in it["files"]:
            print(f"      - {f['name']} ({f['size']} bytes)")
    print()
    return 0


def cmd_update(args, settings: SettingsStore, _showcase: ShowcaseStore, workflows: WorkflowManager) -> int:
    from core.updater import Updater
    upd = Updater(data=settings.root, busy=lambda: bool(workflows.any_running()))
    st = upd.check()
    if args.json:
        print(json.dumps(st, ensure_ascii=False, indent=2))
        return 0
    print(_bold(f"\n✦ Kiểm tra cập nhật HanaFlow (đang dùng v{st['current']})"))
    print(_dim(f"  Kho phát hành: {upd.release_page()}"))
    if st.get("error"):
        print(_warn(f"  {st['error']}\n"))
        return 0
    if st.get("available"):
        print(_ok(f"  ✓ Có bản mới: v{st['latest']}!"))
        if args.install:
            upd.start_install()
            print(_accent("  Đang tiến hành tải / mở trang cài đặt..."))
    else:
        print(_ok(f"  ✓ Đang dùng bản mới nhất (GitHub: v{st.get('latest') or st['current']})."))
    print()
    return 0


def cmd_video(args, settings: SettingsStore, _showcase: ShowcaseStore, workflows: WorkflowManager) -> int:
    from core.muse_accounts import MuseAccountStore
    from core.video_batch import BatchVideoManager
    out_dir = Path(settings.get("video_output_dir") or (workflows.home / "output" / "videos"))
    muse_store = MuseAccountStore(data=settings.root)
    mgr = BatchVideoManager(
        data=settings.root,
        output_dir_getter=lambda: out_dir,
        api_key_getter=lambda: settings.get("gemini_api_key", ""),
        muse_store=muse_store,
    )
    act = args.video_action
    if act == "list":
        jobs = mgr.list_jobs()
        if args.json:
            print(json.dumps({"summary": mgr.summary(), "jobs": jobs}, ensure_ascii=False, indent=2))
            return 0
        s = mgr.summary()
        print(_bold(f"\n🎬 Hàng đợi Tạo Video ({s['total']} mục · Chờ {s['waiting']} · Xong {s['done']} · Lỗi {s['error']})\n"))
        for j in jobs:
            acc = f" [{j['account_email']}]" if j.get("account_email") else ""
            print(f"  [{j['status']:<7}] {j['title']} ({j['engine']}{acc}, {j['aspect']}, {j['duration']}s) — {j['detail']}")
        print()
        return 0
    if act == "add":
        text = Path(args.file).read_text(encoding="utf-8", errors="replace") if args.file else "\n".join(args.prompts or [])
        acc_id = ""
        if args.account:
            found = muse_store.get(args.account)
            if not found:
                raise ValueError(f"Không tìm thấy tài khoản Muse: {args.account}")
            acc_id = found["id"]
        added = mgr.enqueue(
            text,
            engine=args.engine,
            aspect=args.aspect,
            resolution=args.resolution,
            duration=args.duration,
            source_media=args.media or "",
            account_id=acc_id,
            headless=True if args.headless else None,
        )
        print(_ok(f"✓ Đã thêm {len(added)} video vào hàng đợi (chế độ: {args.engine})."))
        return 0
    if act == "run":
        mgr.start()
        mgr.wait()
        s = mgr.summary()
        print(_ok(f"✓ Chạy hàng đợi xong: {s['done']} thành công, {s['error']} lỗi. Thư mục: {out_dir}"))
        return 0 if s["error"] == 0 else 1
    if act == "stitch":
        dest = mgr.stitch_done(destination=args.out or None)
        print(_ok(f"✓ Đã ghép xong video: {dest}"))
        return 0
    return 1


def cmd_edit(args, _settings: SettingsStore, _showcase: ShowcaseStore, workflows: WorkflowManager) -> int:
    from core import auto_edit
    act = args.edit_action
    if act == "analyze":
        bp = auto_edit.analyze_sample(args.sample)
        if args.json:
            print(json.dumps(bp, ensure_ascii=False, indent=2))
            return 0
        s = bp["sample"]
        print(_bold(f"\n✂ Phân tích Video Mẫu: {s['name']}"))
        print(f"  Kích thước : {s['width']}×{s['height']} ({bp['aspect']}) · {s['fps']} fps · {s['duration']}s")
        print(f"  Nhịp cắt   : {bp['shot_count']} cảnh · trung bình {bp['avg_shot_seconds']}s/cảnh ({bp['cuts_per_minute']} cuts/phút)\n")
        for sh in bp["shots"]:
            print(f"    Cảnh {sh['index']:02d}: {sh['start']:.2f}s → {sh['end']:.2f}s ({sh['duration']:.2f}s)")
        print()
        return 0
    if act == "run":
        raw_clips: list[Path] = []
        for entry in args.clips:
            p = Path(entry)
            if p.is_dir():
                raw_clips += sorted(f for f in p.iterdir() if f.is_file() and f.suffix.lower() in (".mp4", ".mov", ".mkv", ".webm"))
            elif p.is_file():
                raw_clips.append(p)
        manifest = auto_edit.prepare_edit_project(
            workflows.home,
            args.sample,
            raw_clips,
            target_aspect=args.aspect,
            instructions=args.note or "",
        )
        if args.mode == "ffmpeg":
            dest = auto_edit.quick_ffmpeg_edit(manifest, resolution=args.resolution)
            print(_ok(f"✓ Đã dựng xong video theo nhịp mẫu (FFmpeg): {dest}"))
            return 0
        auto_edit.run_auto_edit_cli(workflows, manifest, engine=args.engine, on_line=lambda line: print(line, flush=True))
        code = workflows.wait("auto-edit")
        return int(code or 0)
    return 1


def cmd_film(args, settings: SettingsStore, _showcase: ShowcaseStore, workflows: WorkflowManager) -> int:
    from core.film_studio import FilmStudioStore, GITHUB_FILM_STUDIOS
    from core.muse_accounts import MuseAccountStore
    store = FilmStudioStore(
        data=settings.root,
        output_dir_getter=lambda: workflows.home / "output" / "films",
        api_key_getter=lambda: settings.get("gemini_api_key", ""),
        muse_store=MuseAccountStore(data=settings.root),
    )
    act = args.film_action
    if act == "studios":
        if args.json:
            print(json.dumps(GITHUB_FILM_STUDIOS, ensure_ascii=False, indent=2))
            return 0
        print(_bold("\n★ Top Xưởng Làm Phim AI Nhiều Sao Nhất GitHub Theo Từng Ngôn Ngữ\n"))
        for s in GITHUB_FILM_STUDIOS:
            print(f"  • {_bold(s['repo'])}  {_ok(s['stars'])}  {_accent('[' + s['language'] + ']')}")
            print(f"    {s['role']}")
            if s["cli_install"]:
                print(f"    {_dim('Cài nhanh CLI: ' + s['cli_install'])}")
            print()
        return 0
    if act == "list":
        projects = store.list_projects()
        if args.json:
            print(json.dumps(projects, ensure_ascii=False, indent=2))
            return 0
        print(_bold(f"\n🎬 Danh sách Dự Án Xưởng Phim ({len(projects)})\n"))
        for p in projects:
            st = store.project_stats(p)
            print(f"  • {_bold(p['title'])}  {_dim('[' + p['id'] + ']')}")
            print(f"    {st['count']} cảnh · {st['duration_text']} · {st['clips']}/{st['count']} clip · {p.get('aspect')}\n")
        return 0
    if act == "import-srt":
        proj = store.create_from_srt(args.file, title=args.title or "", aspect=args.aspect)
        print(_ok(f"✓ Đã nhập SRT thành dự án «{proj['title']}» ({len(proj['scenes'])} cảnh, id: {proj['id']})."))
        return 0
    if act == "create":
        if args.draft:
            proj = store.create_draft_project(args.title or args.topic[:55], args.topic, args.scenes, args.aspect)
            print(_ok(f"✓ Đã tạo bản nháp «{proj['title']}» ({len(proj['scenes'])} cảnh, id: {proj['id']})."))
            return 0
        store.launch_cli_film_agents(
            workflows,
            args.title or args.topic[:55],
            args.topic,
            num_scenes=args.scenes,
            aspect=args.aspect,
            engine=args.engine,
            on_line=lambda line: print(line, flush=True),
        )
        return int(workflows.wait("film-studio") or 0)
    if act == "render":
        store.render_project_clips(args.project_id, resolution=args.resolution, engine=args.engine)
        store.wait_render()
        print(_ok(f"✓ {store.last_message}"))
        return 0
    if act == "stitch":
        dest = store.stitch_project(args.project_id)
        print(_ok(f"✓ Đã ghép phim hoàn chỉnh: {dest}"))
        return 0
    return 1


def cmd_muse(args, settings: SettingsStore, _showcase: ShowcaseStore, _workflows: WorkflowManager) -> int:
    from core.muse_accounts import MuseAccountStore
    store = MuseAccountStore(data=settings.root)
    act = args.muse_action
    if act == "list":
        accs = store.list_accounts()
        if args.json:
            print(json.dumps({"summary": store.summary(), "accounts": accs}, ensure_ascii=False, indent=2))
            return 0
        sm = store.summary()
        print(_bold(f"\n🌐 Tài khoản Muse & Proxy riêng ({sm['total']} nick · Sẵn sàng {sm['ready']} · Có Proxy {sm['with_proxy']})\n"))
        for a in accs:
            chk = a.get("proxy_check") or {}
            px_stat = f" · ✓ {chk['ms']}ms" if chk.get("state") == "ok" and chk.get("ms") is not None else (
                f" · ✕ {chk.get('error', '')[:40]}" if chk.get("state") == "failed" else ""
            )
            print(f"  • {_bold(a['email'])} {_dim('[' + a['id'] + ']')}  [{a['state']}/{a['health']}]")
            print(f"    Proxy: {a['proxy_label']}{px_stat}  ·  Xong {a['jobs_done']} · Lỗi {a['jobs_failed']}")
        print()
        return 0
    if act == "add":
        acc = store.add_account(
            email=args.email,
            proxy=args.proxy or "",
            mailbox=args.mailbox or "",
            label=args.label or "",
            chat_mode=args.chat_mode,
            headless=args.headless,
        )
        if args.json:
            print(json.dumps(acc, ensure_ascii=False, indent=2))
            return 0
        print(_ok(f"✓ Đã thêm tài khoản Muse {acc['email']} (id: {acc['id']}) · Proxy: {acc['proxy_label']}"))
        return 0
    if act == "import":
        text = Path(args.file).read_text(encoding="utf-8", errors="replace")
        res = store.add_bulk(text)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0
        print(_ok(f"✓ Đã nhập {len(res['added'])} tài khoản Muse."))
        for e in res["errors"]:
            print(_warn(f"  ! {e}"))
        return 0
    if act == "set-proxy":
        acc = store.update_account(args.account, proxy=args.proxy, clear_proxy=(not args.proxy.strip()))
        print(_ok(f"✓ Đã cập nhật Proxy cho {acc['email']}: {acc['proxy_label']}"))
        return 0
    if act == "assign-proxies":
        text = Path(args.file).read_text(encoding="utf-8", errors="replace")
        res = store.assign_proxies_bulk(text, only_empty=args.only_empty)
        print(_ok(f"✓ Đã gán Proxy riêng cho {res['assigned']}/{res['total_accounts']} tài khoản Muse."))
        return 0
    if act == "check-proxy":
        if args.account:
            res = store.check_account_proxy(args.account, wait=True)
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
                return 0
            print(_ok(f"✓ Proxy OK ({res.get('ms')}ms)") if res.get("state") == "ok" else _warn(f"Proxy: {res.get('state')} — {res.get('error')}"))
            return 0 if res.get("state") in ("ok", "untested", "direct") else 1
        n = store.check_all_proxies(wait=True)
        print(_ok(f"✓ Đã kiểm tra xong {n} Proxy của các tài khoản Muse."))
        return 0
    if act == "login":
        acc = store.login_account(args.account)
        print(_ok(f"✓ Đăng nhập Muse thành công trên Chrome: {acc['email']}"))
        return 0
    if act == "check-session":
        res = store.check_session(args.account, headless=not args.show_chrome)
        print(_ok(f"✓ Phiên {args.account}: {res['health']} — {res['detail']}"))
        return 0 if res["health"] == "LIVE" else 1
    if act == "remove":
        store.delete_account(args.account)
        print(_ok(f"✓ Đã xóa tài khoản Muse: {args.account}"))
        return 0
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hanaflow",
        description="HanaFlow Studio CLI — Quảng bá ngách mới, Xưởng Phim AI, Muse Chrome + Proxy riêng & CLI Studio.",
    )
    parser.add_argument("--data-dir", help="Thư mục dữ liệu tùy chỉnh (mặc định data/)")
    parser.add_argument("--workspace", help="Thư mục làm việc tùy chỉnh (mặc định ~/HanaFlow)")
    parser.add_argument("--version", action="version", version=f"HanaFlow {APP_VERSION}")

    sub = parser.add_subparsers(dest="command", required=True)

    # status
    p_status = sub.add_parser("status", help="Kiểm tra Claude Code / Codex CLI và môi trường")
    p_status.add_argument("--json", action="store_true", help="Xuất JSON")
    p_status.add_argument("--fast", action="store_true", help="Bỏ qua bước kiểm tra trạng thái đăng nhập")

    # niches
    p_niches = sub.add_parser("niches", help="Quản lý các ngách quảng bá hiển thị trên giao diện chính")
    ns = p_niches.add_subparsers(dest="niches_action", required=True)
    p_nl = ns.add_parser("list", help="Liệt kê các ngách quảng bá")
    p_nl.add_argument("--json", action="store_true")

    p_ns = ns.add_parser("show", help="Xem chi tiết một ngách")
    p_ns.add_argument("id")
    p_ns.add_argument("--json", action="store_true")

    p_na = ns.add_parser("add", help="Thêm hoặc cập nhật ngách quảng bá")
    p_na.add_argument("--id", default="", help="Mã ngách (bỏ trống để tự tạo)")
    p_na.add_argument("--name", required=True, help="Tên ngách / sản phẩm")
    p_na.add_argument("--headline", default="", help="Tiêu đề nổi bật")
    p_na.add_argument("--badge", default="NGÁCH MỚI", help="Nhãn ngắn trên thẻ")
    p_na.add_argument("--category", default="Sản phẩm", help="Danh mục")
    p_na.add_argument("--desc", default="", help="Mô tả ngắn")
    p_na.add_argument("--highlights", default="", help="Các điểm nổi bật, ngăn cách bằng dấu |")
    p_na.add_argument("--metric", default="", help="Con số / cam kết nổi bật")
    p_na.add_argument("--cta", default="Chạy CLI ngay", help="Chữ trên nút hành động")
    p_na.add_argument("--accent", default="emerald", choices=sorted(ACCENTS.keys()))
    p_na.add_argument("--workflow", default="product-promo", help="Slug workflow gắn kèm")
    p_na.add_argument("--prompt", default="", help="Prompt mẫu khi chạy thử CLI")
    p_na.add_argument("--featured", action="store_true", help="Đưa ngay lên Hero chính")
    p_na.add_argument("--json", action="store_true")

    p_nf = ns.add_parser("feature", help="Ghim ngách lên Hero chính")
    p_nf.add_argument("id")

    p_nd = ns.add_parser("delete", help="Xóa ngách")
    p_nd.add_argument("id")

    # workflows
    p_wf = sub.add_parser("workflows", help="Quản lý Workflow & đồng bộ Skill")
    ws = p_wf.add_subparsers(dest="wf_action", required=True)
    p_wl = ws.add_parser("list", help="Liệt kê workflow")
    p_wl.add_argument("--json", action="store_true")

    p_wc = ws.add_parser("create", help="Tạo workflow mới")
    p_wc.add_argument("name")
    p_wc.add_argument("--command", default="")
    p_wc.add_argument("--desc", default="")

    p_ws = ws.add_parser("sync", help="Đồng bộ skill sang .claude/skills & Codex")
    p_ws.add_argument("slug", nargs="?", default="")
    p_ws.add_argument("--force", action="store_true", help="Ghi đè bản xung đột (sao lưu trước)")

    p_wi = ws.add_parser("import-skill", help="Nhập skill từ thư mục hoặc file .zip")
    p_wi.add_argument("slug")
    p_wi.add_argument("source")
    p_wi.add_argument("--overwrite", action="store_true")

    # run
    p_run = sub.add_parser("run", help="Chạy workflow hoặc chạy trực tiếp một ngách quảng bá qua CLI")
    p_run.add_argument("target", help="ID ngách quảng bá (vd: ugc-san-pham) hoặc slug workflow (vd: product-promo)")
    p_run.add_argument("--engine", default="auto", choices=["auto", "claude", "codex"])
    p_run.add_argument("--mode", default="run", choices=["run", "apply"])
    p_run.add_argument("--topic", default="", help="Chủ đề / thông tin sản phẩm đầu vào")
    p_run.add_argument("--video", default="", help="Đường dẫn file video tham khảo (tùy chọn)")
    p_run.add_argument("--dry-run", action="store_true", help="Chỉ in lệnh và prompt, không thực thi")
    p_run.add_argument("--json", action="store_true", help="Xuất JSON (dùng kèm --dry-run)")

    # outputs
    p_out = sub.add_parser("outputs", help="Xem danh sách kết quả đã tạo trong output/")
    p_out.add_argument("--json", action="store_true")

    # video (Tạo video hàng loạt)
    p_vid = sub.add_parser("video", help="Tạo video hàng loạt (Muse Chrome + Proxy / FFmpeg Promo / Google Veo 3 API) & ghép cảnh")
    vs = p_vid.add_subparsers(dest="video_action", required=True)
    p_vl = vs.add_parser("list", help="Xem hàng đợi tạo video")
    p_vl.add_argument("--json", action="store_true")
    p_va = vs.add_parser("add", help="Thêm hàng loạt prompt vào hàng đợi")
    p_va.add_argument("prompts", nargs="*", help="Các câu prompt (hoặc dùng --file)")
    p_va.add_argument("--file", default="", help="Nhập prompt từ file .txt hoặc .json")
    p_va.add_argument("--engine", default="ffmpeg", choices=["ffmpeg", "veo", "muse"])
    p_va.add_argument("--aspect", default="9:16")
    p_va.add_argument("--resolution", default="720p")
    p_va.add_argument("--duration", type=int, default=5)
    p_va.add_argument("--media", default="", help="Ảnh/video nền (FFmpeg) hoặc ảnh tham chiếu (Muse)")
    p_va.add_argument("--account", default="", help="Email hoặc ID tài khoản Muse cụ thể (bỏ trống = xoay vòng song song)")
    p_va.add_argument("--headless", action="store_true", help="Chạy ẩn Chrome khi tạo video Muse")
    vs.add_parser("run", help="Chạy toàn bộ hàng đợi video đang chờ")
    p_vst = vs.add_parser("stitch", help="Ghép các video đã xong thành 1 file MP4")
    p_vst.add_argument("--out", default="", help="Đường dẫn file MP4 đầu ra")

    # muse (Tài khoản Muse & Proxy riêng từng nick)
    p_ms = sub.add_parser("muse", help="Quản lý tài khoản Muse & gắn Proxy riêng cho từng nick Chrome")
    ms = p_ms.add_subparsers(dest="muse_action", required=True)
    p_ml = ms.add_parser("list", help="Liệt kê tài khoản Muse & Proxy đang gắn")
    p_ml.add_argument("--json", action="store_true")
    p_ma = ms.add_parser("add", help="Thêm 1 tài khoản Muse kèm Proxy riêng")
    p_ma.add_argument("email", help="Email tài khoản Muse")
    p_ma.add_argument("--proxy", default="", help="Proxy riêng: IP:port:user:pass, http://host:port hoặc socks5://host:port")
    p_ma.add_argument("--mailbox", default="", help="Link hộp thư nhận mã OTP (tùy chọn)")
    p_ma.add_argument("--label", default="", help="Tên gợi nhớ")
    p_ma.add_argument("--chat-mode", default="auto", choices=["auto", "main", "side"])
    p_ma.add_argument("--headless", action="store_true")
    p_ma.add_argument("--json", action="store_true")
    p_mi = ms.add_parser("import", help="Nhập hàng loạt tài khoản từ file .txt (mỗi dòng: email|proxy|mailbox)")
    p_mi.add_argument("file")
    p_mi.add_argument("--json", action="store_true")
    p_msp = ms.add_parser("set-proxy", help="Gắn hoặc gỡ Proxy riêng cho 1 tài khoản Muse")
    p_msp.add_argument("account", help="Email hoặc ID tài khoản Muse")
    p_msp.add_argument("proxy", nargs="?", default="", help="Chuỗi Proxy (bỏ trống để gỡ về trực tiếp)")
    p_map = ms.add_parser("assign-proxies", help="Gán file danh sách Proxy 1-1 cho từng tài khoản Muse")
    p_map.add_argument("file", help="File text mỗi dòng 1 Proxy")
    p_map.add_argument("--only-empty", action="store_true")
    p_mcp = ms.add_parser("check-proxy", help="Kiểm tra tốc độ & kết nối Proxy của tài khoản Muse")
    p_mcp.add_argument("account", nargs="?", default="", help="Email hoặc ID (bỏ trống = test tất cả)")
    p_mcp.add_argument("--json", action="store_true")
    p_mlg = ms.add_parser("login", help="Mở Chrome với Proxy riêng của nick để đăng nhập Muse")
    p_mlg.add_argument("account", help="Email hoặc ID tài khoản Muse")
    p_mcs = ms.add_parser("check-session", help="Kiểm tra phiên Muse LIVE qua Proxy riêng")
    p_mcs.add_argument("account", help="Email hoặc ID tài khoản Muse")
    p_mcs.add_argument("--show-chrome", action="store_true")
    p_mrm = ms.add_parser("remove", help="Xóa tài khoản Muse & hồ sơ Chrome riêng")
    p_mrm.add_argument("account", help="Email hoặc ID tài khoản Muse")

    # edit (Tự động Edit video theo video mẫu)
    p_ed = sub.add_parser("edit", help="Tự động edit video theo video mẫu (Claude Code / Codex / FFmpeg)")
    es = p_ed.add_subparsers(dest="edit_action", required=True)
    p_ea = es.add_parser("analyze", help="Phân tích nhịp cắt cảnh của video mẫu")
    p_ea.add_argument("sample", help="Đường dẫn file video mẫu")
    p_ea.add_argument("--json", action="store_true")
    p_er = es.add_parser("run", help="Chạy tự động edit kho clip theo video mẫu")
    p_er.add_argument("--sample", required=True, help="Đường dẫn video mẫu")
    p_er.add_argument("--clips", nargs="+", required=True, help="Danh sách file hoặc thư mục chứa clip thô")
    p_er.add_argument("--mode", default="ai", choices=["ai", "ffmpeg"], help="ai = Claude/Codex CLI, ffmpeg = dựng nhanh theo nhịp mẫu")
    p_er.add_argument("--engine", default="auto", choices=["auto", "claude", "codex"])
    p_er.add_argument("--aspect", default="auto")
    p_er.add_argument("--resolution", default="1080p")
    p_er.add_argument("--note", default="", help="Yêu cầu dựng bổ sung")

    # film (Xưởng Làm Phim AI)
    p_flm = sub.add_parser("film", help="Xưởng Làm Phim AI: danh sách dự án, nhập SRT, tạo phim bằng AI Agent, render & ghép phim")
    fs = p_flm.add_subparsers(dest="film_action", required=True)
    p_fl = fs.add_parser("list", help="Liệt kê các dự án phim")
    p_fl.add_argument("--json", action="store_true")
    p_fst = fs.add_parser("studios", help="Xem top Xưởng Làm Phim AI nhiều sao nhất GitHub theo ngôn ngữ")
    p_fst.add_argument("--json", action="store_true")
    p_fsrt = fs.add_parser("import-srt", help="Nhập file phụ đề .srt thành Storyboard phim")
    p_fsrt.add_argument("file", help="Đường dẫn file .srt")
    p_fsrt.add_argument("--title", default="")
    p_fsrt.add_argument("--aspect", default="16:9")
    p_fcr = fs.add_parser("create", help="Tạo dự án phim mới bằng AI Agent CLI (hoặc --draft)")
    p_fcr.add_argument("--topic", required=True, help="Ý tưởng / câu chuyện / sản phẩm")
    p_fcr.add_argument("--title", default="")
    p_fcr.add_argument("--scenes", type=int, default=6)
    p_fcr.add_argument("--aspect", default="16:9")
    p_fcr.add_argument("--engine", default="auto", choices=["auto", "claude", "codex"])
    p_fcr.add_argument("--draft", action="store_true", help="Tạo bản nháp nhanh offline")
    p_frn = fs.add_parser("render", help="Tạo clip MP4 hàng loạt cho các cảnh trong dự án")
    p_frn.add_argument("project_id")
    p_frn.add_argument("--resolution", default="720p")
    p_frn.add_argument("--engine", default="ffmpeg", choices=["ffmpeg", "muse"])
    p_fmg = fs.add_parser("stitch", help="Ghép các clip của dự án thành 1 phim hoàn chỉnh")
    p_fmg.add_argument("project_id")

    # update
    p_upd = sub.add_parser("update", help="Kiểm tra hoặc tải bản cập nhật Windows (.exe) mới nhất từ GitHub Releases")
    p_upd.add_argument("--install", action="store_true", help="Tải và chạy bộ cài (hoặc mở trang Releases)")
    p_upd.add_argument("--json", action="store_true")

    # gui
    sub.add_parser("gui", help="Mở giao diện Desktop PySide6")

    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    parser = build_parser()
    args = parser.parse_args(argv)
    settings, showcase, workflows = build_context(args.data_dir, args.workspace)

    try:
        if args.command == "status":
            return cmd_status(args, settings, showcase, workflows)
        if args.command == "niches":
            return cmd_niches(args, settings, showcase, workflows)
        if args.command == "workflows":
            return cmd_workflows(args, settings, showcase, workflows)
        if args.command == "run":
            return cmd_run(args, settings, showcase, workflows)
        if args.command == "outputs":
            return cmd_outputs(args, settings, showcase, workflows)
        if args.command == "video":
            return cmd_video(args, settings, showcase, workflows)
        if args.command == "muse":
            return cmd_muse(args, settings, showcase, workflows)
        if args.command == "edit":
            return cmd_edit(args, settings, showcase, workflows)
        if args.command == "film":
            return cmd_film(args, settings, showcase, workflows)
        if args.command == "update":
            return cmd_update(args, settings, showcase, workflows)
        if args.command == "gui":
            from ui.app import launch_gui
            return launch_gui(settings, showcase, workflows)
    except (WorkflowError, ValueError, OSError) as err:
        print(_err(f"✕ Lỗi: {err}"), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
