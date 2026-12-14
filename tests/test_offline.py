"""Offline tests: no request leaves the computer. Run: python -m unittest discover tests"""
import io
import logging
import sys
import tempfile
import unittest
from pathlib import Path

import requests
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import crawler
import vqd_gallery


def fake_session(body):
    class Session:
        def get(self, url, **kwargs):
            response = requests.Response()
            response.status_code, response._content = 200, body
            return response
    return Session()


def noisy_jpeg():
    buffer = io.BytesIO()
    Image.effect_noise((600, 600), 90).save(buffer, "JPEG", quality=95)
    return buffer.getvalue()


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        crawler.BASE_DIR = Path(self.tmp.name)
        crawler.REQUEST_DELAY = 0
        crawler._claimed.clear()
        crawler.STOP.clear()
        self.log = logging.getLogger("test")
        self.log.disabled = True
        self.session = fake_session(noisy_jpeg())
        self.url = "https://example.org/viewer.php?" + "x" * 200

    def tearDown(self):
        self.tmp.cleanup()

    def save(self, url):
        return crawler.download_image(self.session, url, "https://example.org/page",
                                      "bing", "q", "gobierno", 2015, 0, self.log)

    def test_provenance_extension_and_resume(self):
        saved = self.save(self.url)
        self.assertEqual(saved.suffix, ".jpg")
        line = (saved.parent / "metadata.txt").read_text(encoding="utf-8")
        self.assertIn(self.url, line)
        self.assertIn("https://example.org/page", line)
        crawler._claimed.clear()                      # as in a new session
        self.assertIsNone(self.save(self.url))
        self.assertIsNotNone(self.save(self.url + "-other"))

    def test_small_files_are_discarded(self):
        self.session = fake_session(b"tiny")
        self.assertIsNone(self.save(self.url))

    def test_stop(self):
        crawler.STOP.set()
        self.assertIsNone(self.save(self.url))

    def test_gallery_with_one_robot(self):
        self.save(self.url)
        index = vqd_gallery.build(crawler.BASE_DIR)
        page = (index.parent / "2015.html").read_text(encoding="utf-8")
        self.assertIn("../gobierno/2015/", page)
        self.assertIn("bing", page)


if __name__ == "__main__":
    unittest.main()
