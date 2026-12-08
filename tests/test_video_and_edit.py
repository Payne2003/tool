"""Integration tests thực tế cho Tạo Video Hàng Loạt & Tự Động Edit Video Theo Video Mẫu (FFmpeg thật)."""
import tempfile
import unittest
from pathlib import Path

from core import auto_edit, video_tools
from core.video_batch import BatchVideoManager, parse_prompts_input


class VideoBatchAndAutoEditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_parse_prompts_text_and_json(self):
        plain = parse_prompts_input("Cảnh 1: mở đầu\nCảnh 2: cận sản phẩm\n")
        self.assertEqual(len(plain), 2)

        js = parse_prompts_input('{"scenes": [{"scene": 1, "duration": 6, "prompt": "Close up espresso"}]}')
        self.assertEqual(len(js), 1)
        self.assertEqual(js[0]["duration"], 6)

    def test_batch_ffmpeg_render_stitch_and_auto_edit(self):
        out_dir = self.root / "videos"
        mgr = BatchVideoManager(data=self.root / "data", output_dir_getter=lambda: out_dir)
        added = mgr.enqueue(
            "Hook 1: Review may pha ca phe mini\nCanh 2: Can canh tach espresso",
            engine="ffmpeg",
            aspect="9:16",
            resolution="720p",
            duration=2,
        )
        self.assertEqual(len(added), 2)

        mgr.start()
        mgr.wait(timeout=60)
        summary = mgr.summary()
        self.assertEqual(summary["done"], 2)
        self.assertEqual(summary["error"], 0)

        # Ghép 2 video vừa tạo thành 1 video mẫu (~4s, có 1 điểm chuyển cảnh)
        merged = mgr.stitch_done(self.root / "sample_ref.mp4")
        self.assertTrue(video_tools.valid_mp4(merged))
        info = video_tools.probe(merged)
        self.assertGreaterEqual(info["duration"], 3.5)

        # Phân tích nhịp cắt & dựng Auto-Edit bằng FFmpeg khớp blueprint video mẫu
        ws = self.root / "ws"
        manifest = auto_edit.prepare_edit_project(
            ws,
            merged,
            mgr.done_video_paths(),
            target_aspect="9:16",
            instructions="Giữ đúng nhịp cắt video mẫu",
        )
        self.assertGreaterEqual(manifest["blueprint"]["shot_count"], 1)
        self.assertTrue((ws / "auto-edit" / manifest["project"] / "edit_blueprint.json").is_file())

        edited = auto_edit.quick_ffmpeg_edit(manifest, resolution="720p")
        self.assertTrue(video_tools.valid_mp4(edited))


if __name__ == "__main__":
    unittest.main()
