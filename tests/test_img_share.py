import http.client
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "scripts" / "img-share-server.py"
DATA = bytes(range(256)) * 40


class ImgShareTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.share = self.dir / "share"
        self.share.mkdir()
        (self.share / "film.mp4").write_bytes(DATA)
        (self.share / "index.html").write_text("")
        server = subprocess.Popen(
            [sys.executable, SERVER, "127.0.0.1", str(self.port), self.share]
        )
        self.addCleanup(server.wait)
        self.addCleanup(server.terminate)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", self.port), 1).close()
                return
            except OSError:
                time.sleep(0.05)
        self.fail("the server did not start")

    def get(self, path, range_header=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(connection.close)
        connection.request("GET", path, headers={"Range": range_header} if range_header else {})
        response = connection.getresponse()
        return response, response.read()

    def test_whole_file(self):
        response, body = self.get("/film.mp4")
        self.assertEqual((response.status, body), (200, DATA))
        self.assertEqual(response.headers["Accept-Ranges"], "bytes")

    def test_ranges(self):
        size = len(DATA)
        for header, start, end in (
            ("bytes=0-1", 0, 1),
            ("bytes=5000-5099", 5000, 5099),
            ("bytes=10000-", 10000, size - 1),
            ("bytes=-500", size - 500, size - 1),
            (f"bytes=9000-{size * 2}", 9000, size - 1),
        ):
            with self.subTest(header):
                response, body = self.get("/film.mp4", header)
                self.assertEqual(response.status, 206)
                self.assertEqual(response.headers["Content-Range"], f"bytes {start}-{end}/{size}")
                self.assertEqual(body, DATA[start : end + 1])

    def test_range_past_the_end(self):
        response, _ = self.get("/film.mp4", f"bytes={len(DATA)}-")
        self.assertEqual(response.status, 416)

    def test_gallery_plays_videos_and_links_images(self):
        fake = self.dir / "fake"
        fake.mkdir()
        (fake / "tailscale").write_text("#!/bin/sh\necho 127.0.0.1\n")
        (fake / "nc").write_text("#!/bin/sh\nexit 0\n")
        for tool in fake.iterdir():
            tool.chmod(0o755)
        (self.dir / "a.PNG").write_bytes(b"image")
        (self.dir / "b.mp4").write_bytes(b"video")
        env = {
            **os.environ,
            "PATH": f"{fake}:{os.environ['PATH']}",
            "IMG_SHARE_DIR": str(self.share),
            "IMG_SHARE_PORT": str(self.port),
        }
        url = subprocess.run(
            [ROOT / "bin" / "bin" / "img-share", self.dir / "a.PNG", self.dir / "b.mp4"],
            env=env, check=True, capture_output=True, text=True,
        ).stdout.strip()
        _, body = self.get("/" + url.rsplit("/", 1)[1])
        page = body.decode()
        self.assertEqual((page.count("<img "), page.count("<video ")), (1, 1))
        self.assertIn('.mp4" controls playsinline', page)


if __name__ == "__main__":
    unittest.main()
