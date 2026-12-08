"""Tests cho Xưởng Làm Phim AI (core/film_studio.py): SRT import, storyboard, render clip + thumbnail thật, ghép phim."""
import tempfile
import unittest
from pathlib import Path

from core import video_tools
from core.film_studio import FilmStudioStore, GITHUB_FILM_STUDIOS, parse_srt


class FilmStudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = FilmStudioStore(
            data=self.root / "data",
            output_dir_getter=lambda: self.root / "films",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_github_catalog_and_default_demo(self):
        self.assertGreaterEqual(len(GITHUB_FILM_STUDIOS), 5)
        projects = self.store.list_projects()
        self.assertGreaterEqual(len(projects), 1)
        self.assertEqual(len(projects[0]["scenes"]), 6)

    def test_srt_import_render_thumbs_and_stitch(self):
        srt = self.root / "co_dai.srt"
        srt.write_text(
            "1\n00:00:00,000 --> 00:00:02,000\nBan mo mat khi anh nang dau tien cham vao mat.\n\n"
            "2\n00:00:02,000 --> 00:00:04,000\nBan ngoi day tren tam da thu trong leu co dai.\n",
            encoding="utf-8",
        )
        parsed = parse_srt(srt.read_text(encoding="utf-8"))
        self.assertEqual(len(parsed), 2)

        proj = self.store.create_from_srt(srt, title="Nguoi Co Dai")
        self.assertEqual(len(proj["scenes"]), 2)

        # Render 2 cảnh thành clip MP4 thật + trích ảnh thumbnail thật
        self.store.render_project_clips(proj["id"], resolution="720p")
        self.store.wait_render(timeout=60)
        updated = self.store.get_project(proj["id"])
        st = self.store.project_stats(updated)
        self.assertEqual(st["clips"], 2)
        self.assertEqual(st["thumbs"], 2)
        self.assertTrue(st["done"])

        # Ghép 2 clip thành phim hoàn chỉnh
        movie = self.store.stitch_project(proj["id"])
        self.assertTrue(video_tools.valid_mp4(movie))


if __name__ == "__main__":
    unittest.main()
