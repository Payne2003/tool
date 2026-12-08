#!/usr/bin/env python3
"""Điểm khởi động chính của HanaFlow Studio.

- `python main.py`                     → Mở giao diện Desktop PySide6
- `python main.py --cli ...`           → Chạy trực tiếp ở chế độ dòng lệnh CLI
- `python main.py --self-check [file]` → Kiểm tra nhanh thư viện sau khi đóng gói .exe
"""
import sys
import traceback
from pathlib import Path


def self_check(output_file: str | None = None) -> int:
    try:
        from PySide6.QtWidgets import QApplication  # noqa: F401
        import certifi
        if not Path(certifi.where()).is_file():
            raise RuntimeError("Thiếu chứng chỉ certifi")
        from selenium import webdriver  # noqa: F401
        from selenium.webdriver.chrome.service import Service  # noqa: F401
        from selenium.webdriver.common.selenium_manager import SeleniumManager
        manager = SeleniumManager()._get_binary()
        if not manager.is_file():
            raise RuntimeError(f"Thiếu selenium-manager: {manager}")
        import core.agent_cli  # noqa: F401
        import core.muse_accounts  # noqa: F401
        import core.muse_chrome  # noqa: F401
        import core.proxy_bridge  # noqa: F401
        import core.showcase  # noqa: F401
        import core.updater  # noqa: F401
        import core.workflows  # noqa: F401
        import ui.app  # noqa: F401
        result, code = "ok", 0
    except Exception:
        result, code = traceback.format_exc(), 1

    if output_file:
        Path(output_file).write_text(result, encoding="utf-8")
    else:
        print(result, file=sys.stdout if code == 0 else sys.stderr)
    return code


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--self-check" in args:
        idx = args.index("--self-check")
        out = args[idx + 1] if len(args) > idx + 1 else None
        return self_check(out)
    if args and args[0] == "--cli":
        import cli
        return cli.main(args[1:])
    if args and args[0] in ("status", "niches", "workflows", "run", "outputs", "update", "video", "muse", "edit", "film", "-h", "--help", "--version"):
        import cli
        return cli.main(args)

    from ui.app import launch_gui
    return launch_gui()


if __name__ == "__main__":
    raise SystemExit(main())
