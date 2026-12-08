"""Unit tests cho core (ShowcaseStore, WorkflowManager, skill_sync, agent_cli)."""
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from core import agent_cli, skill_sync
from core.showcase import ShowcaseStore
from core.workflows import WorkflowManager, codex_line, stream_line


class ShowcaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ShowcaseStore(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def test_defaults_and_hero(self):
        niches = self.store.list_niches()
        self.assertGreaterEqual(len(niches), 4)
        hero = self.store.featured_niche()
        self.assertIsNotNone(hero)
        self.assertTrue(hero["featured"])

    def test_crud_and_feature_pinning(self):
        created = self.store.save_niche(
            {
                "name": "Review Mỹ Phẩm AI",
                "badge": "HOT 2026",
                "category": "Làm đẹp",
                "headline": "Tạo kịch bản review son & skincare trong 1 phút",
                "highlights": "Hook giữ chân\nPrompt cận cảnh",
                "accent": "rose",
                "workflow_slug": "product-promo",
                "featured": True,
            }
        )
        self.assertEqual(created["id"], "review-my-pham-ai")
        self.assertTrue(created["featured"])
        self.assertEqual(self.store.featured_niche()["id"], "review-my-pham-ai")
        self.assertEqual(len(created["highlights"]), 2)

        # Chuyển Hero sang ngách khác
        self.store.set_featured("wildlife-cinematic")
        self.assertEqual(self.store.featured_niche()["id"], "wildlife-cinematic")

        # Xóa ngách vừa tạo
        self.assertTrue(self.store.delete_niche("review-my-pham-ai"))
        self.assertIsNone(self.store.get_niche("review-my-pham-ai"))

    def test_brand_persistence_and_banner_import(self):
        self.store.save_brand({"name": "NovaPromo", "announcement": "Ra mắt ngách mới!"})
        self.assertEqual(self.store.brand()["name"], "NovaPromo")

        img = Path(self.tmp.name) / "sample.png"
        img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
        saved_path = self.store.import_banner_image(img, "my-niche")
        self.assertTrue(Path(saved_path).is_file())


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name) / "ws"
        self.mgr = WorkflowManager(lambda: self.ws)
        self.mgr.ensure_defaults()

    def tearDown(self):
        self.tmp.cleanup()

    def test_builtin_workflows_and_crud(self):
        items = self.mgr.list()
        slugs = {w["slug"] for w in items}
        self.assertTrue({"product-promo", "short-story", "wildlife"}.issubset(slugs))

        custom = self.mgr.save({"name": "Review Công Nghệ", "description": "Test workflow"})
        self.assertEqual(custom["slug"], "review-cong-nghe")
        self.assertTrue(len(custom["skills"]) >= 1)

        self.mgr.delete(custom["slug"])
        self.assertNotIn(custom["slug"], {w["slug"] for w in self.mgr.list()})

    def test_safe_zip_import_and_protected_sync(self):
        zpath = Path(self.tmp.name) / "demo-skill.zip"
        with zipfile.ZipFile(zpath, "w") as z:
            z.writestr("demo-skill/SKILL.md", "---\nname: demo-skill\ndescription: Demo\n---\n# Demo\n")
        imported = self.mgr.import_skills("product-promo", zpath)
        self.assertEqual(imported, ["demo-skill"])

        # Đồng bộ lần 1 (chỉ test đích local để không đụng ~/.codex/skills thật)
        claude_dest = self.ws / ".claude" / "skills"
        report1 = skill_sync.sync_skills(
            [self.ws / "workflows" / "product-promo" / "skills" / "demo-skill"],
            [("claude", claude_dest)],
            self.ws / "skillcenter" / "sync.json",
            self.ws / "skillcenter" / "backups",
            "product-promo",
        )
        self.assertEqual(report1[0]["status"], "copied")

        # Giả lập người dùng sửa tay bản đích → đồng bộ lần 2 phải báo conflict, không ghi đè
        (claude_dest / "demo-skill" / "SKILL.md").write_text("edited by user", encoding="utf-8")
        self.mgr.write_skill("product-promo", "demo-skill", "---\nname: demo-skill\n---\n# Updated\n")
        report2 = skill_sync.sync_skills(
            [self.ws / "workflows" / "product-promo" / "skills" / "demo-skill"],
            [("claude", claude_dest)],
            self.ws / "skillcenter" / "sync.json",
            self.ws / "skillcenter" / "backups",
            "product-promo",
        )
        self.assertEqual(report2[0]["status"], "conflict")
        self.assertEqual((claude_dest / "demo-skill" / "SKILL.md").read_text(encoding="utf-8"), "edited by user")

    def test_stream_parsers(self):
        c_line = json.dumps({"type": "system", "subtype": "init", "model": "claude-sonnet"})
        self.assertIn("claude-sonnet", stream_line(c_line))

        x_line = json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "Xin chào"}})
        self.assertIn("Xin chào", codex_line(x_line))

    def test_mocked_cli_execution(self):
        # Tạo script Python giả lập Claude CLI xuất stream-json
        fake_cli = Path(self.tmp.name) / "fake_claude.py"
        fake_cli.write_text(
            "import json, sys\n"
            "_ = sys.stdin.read()\n"
            "print(json.dumps({'type':'system','subtype':'init','model':'fake-sonnet'}))\n"
            "print(json.dumps({'type':'result','is_error':False,'result':'Xong kịch bản mẫu'}))\n",
            encoding="utf-8",
        )
        if os.name == "nt":
            wrapper = Path(self.tmp.name) / "fake_claude.cmd"
            wrapper.write_text(f'@echo off\r\n"{sys.executable}" "{fake_cli}" %*\r\n', encoding="utf-8")
        else:
            wrapper = Path(self.tmp.name) / "fake_claude.sh"
            wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{fake_cli}" "$@"\n', encoding="utf-8")
            wrapper.chmod(0o755)

        lines = []
        self.mgr.run(
            "product-promo",
            engine="claude",
            topic="Sản phẩm test CLI",
            on_line=lines.append,
            exe_override=str(wrapper),
        )
        code = self.mgr.wait("product-promo", timeout=10)
        self.assertEqual(code, 0)
        joined = "\n".join(lines)
        self.assertIn("fake-sonnet", joined)
        self.assertIn("Xong kịch bản mẫu", joined)

    def test_models_store(self):
        agent_cli.save_models(self.ws, {"claude": "sonnet", "codex": "o3"})
        self.assertEqual(agent_cli.models(self.ws), {"claude": "sonnet", "codex": "o3"})


if __name__ == "__main__":
    unittest.main()
