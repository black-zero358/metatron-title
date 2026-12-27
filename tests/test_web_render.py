"""Exercise the loopback boundary and the actual CPU/FFmpeg export paths."""

import io
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

from tools.web_render import KEEP, PAGES, ROOT, RequestError, Server, options


class TestOptions(unittest.TestCase):
    def test_cli_arguments(self):
        args, total, filename = options(dict(
            format="mov", layer="all", resolution="4k", sharpness=0, title="--output",
            subtitle="-o", noSubtitle=True, lights=False, line=False, burst=False,
        ))
        self.assertEqual(total, 312)
        self.assertEqual(filename, "Metatron-4k.mov")
        self.assertEqual(args, [
            "--resolution", "4k", "--layer", "all",
            "--title=--output", "--subtitle=-o", "--no-subtitle", "--no-lights", "--no-line",
            "--no-burst", "--sharpness=0", "--start", "-12", "--end", "300",
        ])
        args, total, _ = options(dict(format="mp4", start=0, end=2, sharpness=None, lights=True))
        self.assertEqual(total, 2)
        self.assertNotIn("--no-lights", args)
        self.assertFalse(any(a.startswith("--sharpness") for a in args))

    def test_invalid_inputs(self):
        for bad in [
            {"format": "png"}, {"format": "png", "frame": 300}, {"frame": True},
            {"start": -13}, {"end": 301}, {"start": 1, "end": 1}, {"start": 0.5},
            {"title": " "}, {"subtitle": "x" * 65}, {"title": "\n"}, {"title": "\ud800"},
            {"layer": {}}, {"resolution": "720p"}, {"lights": 0}, {"line": "true"},
            {"sharpness": False}, {"sharpness": float("nan")}, {"sharpness": 2.1},
            {"format": "../../a.mov"}, {"font": "/etc/passwd"}, {"output": "elsewhere"},
            {"args": ["--analytic"]}, {"device": "cuda"}, {"encoder": "nvenc"},
        ]:
            with self.subTest(bad=bad), self.assertRaises(RequestError):
                options({"format": "mov", **bad})


class TestBridge(unittest.TestCase):
    def setUp(self):
        work = ROOT / ".work"
        work.mkdir(exist_ok=True)
        self.web = Path(self.enterContext(tempfile.TemporaryDirectory(dir=work)))
        self.server = self.enterContext(Server(port=0, web=self.web))
        thread = threading.Thread(target=self.server.serve_forever, args=(0.05,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)
        self.pages = {"Origin": PAGES, "Authorization": f"Bearer {self.server.token}"}

    def request(self, method, url, status=200, data=None, headers=None):
        headers = {"Origin": self.server.origin} if headers is None else headers.copy()
        if data is not None and not isinstance(data, bytes):
            data = json.dumps(data).encode()
            headers.setdefault("Content-Type", "application/json")
        conn = HTTPConnection(*self.server.server_address, timeout=15)
        try:
            conn.request(method, url, data, headers)
            response = conn.getresponse()
            body = response.read()
            self.assertEqual(response.status, status, body[:200])
            if response.headers.get_content_type() == "application/json":
                body = json.loads(body)
            return body, response.headers
        finally:
            conn.close()

    def submit(self, **opts):
        data, _ = self.request("POST", "/api/jobs", 202, opts, self.pages)
        self.assertEqual(data["status"], "running")
        return "/api/jobs/" + data["id"]

    def result(self, url, status="done"):
        self.server.worker.join(timeout=60)
        body, _ = self.request("GET", url, headers=self.pages)
        self.assertEqual(body["status"], status, body)
        return body

    def test_static_allowlist_and_no_build(self):
        body, _ = self.request("GET", "/")
        self.assertIn(b"pnpm dev", body)
        self.assertNotIn(self.server.token.encode(), body)
        dist = self.web / "dist"
        dist.mkdir()
        (dist / "editor.js").write_bytes(b"export {}")
        (dist / "private.json").write_bytes(b"{}")
        (self.web / "public.json").write_text('["editor.js"]')
        body, headers = self.request("GET", "/editor.js?rev=v1")
        self.assertEqual(body, b"export {}")
        self.assertEqual(headers.get_content_type(), "text/javascript")
        for private in ("/private.json", "/../public.json", "/%2e%2e/public.json", "/render.py"):
            self.request("GET", private, 404)

    def test_origin_host_and_pairing(self):
        info, _ = self.request("GET", "/api/status", headers={})
        self.assertEqual(info, dict(version=1, busy=False, font=None, device="cpu", encoder="x264"))
        _, preflight = self.request("OPTIONS", "/api/jobs", 204, headers={"Origin": PAGES})
        self.assertEqual(preflight["Access-Control-Allow-Origin"], PAGES)
        self.assertIn("Authorization", preflight["Access-Control-Allow-Headers"])
        self.assertEqual(preflight["Access-Control-Allow-Private-Network"], "true")
        _, denied = self.request("GET", "/api/status", 401, headers={"Origin": PAGES})
        self.assertEqual(denied["Access-Control-Allow-Origin"], PAGES)
        self.request("GET", "/api/status", headers=self.pages)
        for headers in [
            {}, {"Origin": "null"}, {**self.pages, "Origin": PAGES + ".example.com"},
            {**self.pages, "Host": "attacker.example.com"},
        ]:
            _, response = self.request("POST", "/api/jobs", 403, dict(format="mov"), headers)
            self.assertIsNone(response.get("Access-Control-Allow-Origin"))
        self.request("GET", "/api/status", 403, headers={"Sec-Fetch-Site": "cross-site"})
        self.request("POST", "/api/jobs", 415, b"{}")
        self.request("POST", "/api/jobs", 400, b"{", {"Origin": self.server.origin,
                                                     "Content-Type": "application/json"})
        self.request("POST", "/api/jobs", 413, {"title": "X" * 9000})
        self.request("POST", "/api/jobs", 400, ["--help"])
        self.assertFalse(self.server.jobs)

    def test_busy_cancel_and_error_cleanup(self):
        url = self.submit(format="zip")
        self.request("POST", "/api/jobs", 409, dict(format="mp4"))
        self.request("DELETE", url, 401, headers={"Origin": PAGES})
        stopped, _ = self.request("DELETE", url)
        self.assertEqual(stopped["status"], "cancelled")
        self.assertFalse(self.server.active)
        self.assertEqual(list(Path(self.server.work.name).iterdir()), [])
        with patch("tools.web_render.subprocess.Popen", side_effect=OSError("private/path")), \
                patch("sys.stderr", new_callable=io.StringIO):
            failure = self.result(self.submit(format="mp4"), "error")
        self.assertNotIn("private/path", failure["error"])
        self.assertNotIn("download", failure)
        self.assertEqual(list(Path(self.server.work.name).iterdir()), [])

    def test_disk_limit_and_progress(self):
        with patch("tools.web_render.shutil.disk_usage") as usage:
            usage.return_value.free = 0
            self.request("POST", "/api/jobs", 507, {"format": "mov"})
        self.server.font = self.web / "字体.ttf"
        self.server.device = "cuda"
        self.server.encoder = "nvenc"
        progress, resume = threading.Event(), threading.Event()

        def lines():
            yield "F000  13/312  0.4s\n"
            progress.set()
            resume.wait(timeout=10)

        with patch("tools.web_render.subprocess.Popen") as spawn:
            proc = spawn.return_value
            proc.__enter__.return_value = proc
            proc.wait.return_value = 0
            proc.stdout = lines()
            url = self.submit(format="mp4", resolution="4k")
            try:
                self.assertTrue(progress.wait(timeout=10))
                info, _ = self.request("GET", "/api/status", headers=self.pages)
                self.assertEqual(info, dict(
                    version=1, busy=True, font="字体.ttf", device="cuda", encoder="nvenc",
                ))
                job, _ = self.request("GET", url)
                self.assertEqual((job["completed"], job["total"]), (13, 312))
                argv, = spawn.call_args.args
                self.assertIn(f"--font={self.server.font}", argv)
                self.assertEqual(argv[argv.index("--device") + 1], "cuda")
                self.assertEqual(argv[argv.index("--encoder") + 1], "nvenc")
                self.assertIn("4k", argv)
                Path(argv[-1]).write_bytes(b"test")
            finally:
                resume.set()
            self.assertEqual(self.result(url)["completed"], 312)

    def test_png_zip_match_cli_and_expire(self):
        # Use exactly the same render.py entry point as direct command-line users.
        reference = self.web / "direct.png"
        subprocess.run([
            sys.executable, str(ROOT / "render.py"), "--device", "cpu", "--frame", "135",
            "--title", "of", "--no-subtitle", "--no-lights", "--no-line", "--no-burst",
            "--sharpness", "0.5", "-o", str(reference),
        ], cwd=ROOT, stdout=subprocess.DEVNULL, check=True)
        settings = dict(title="of", noSubtitle=True, lights=False, line=False, burst=False, sharpness=0.5)
        frame = self.result(self.submit(format="png", frame=135, **settings))
        payload, headers = self.request("GET", frame["download"], headers={"Origin": PAGES})
        self.assertEqual(headers["Access-Control-Allow-Origin"], PAGES)
        self.assertIn('filename="Frame-06735.png"', headers["Content-Disposition"])
        self.assertEqual(len(payload), frame["size"])
        self.assertEqual(payload, reference.read_bytes())
        sequence = self.result(self.submit(format="zip", start=134, end=136, **settings))
        payload, _ = self.request("GET", sequence["download"], headers={})
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            self.assertEqual(archive.namelist(), ["06734.png", "06735.png"])
            self.assertEqual(archive.read("06735.png"), reference.read_bytes())
        self.request("DELETE", "/api/jobs/" + sequence["id"])
        self.request("GET", sequence["download"], 404)
        with self.server.lock:
            self.server.jobs[frame["id"]].since -= KEEP + 1
        self.server.service_actions()
        self.request("GET", frame["download"], 404)
        self.assertEqual(list(Path(self.server.work.name).iterdir()), [])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "需要 FFmpeg 和 FFprobe")
    def test_video_codecs(self):
        for fmt, codec, pixels in [("mov", "qtrle", "argb"), ("mp4", "h264", "yuv420p")]:
            with self.subTest(fmt=fmt):
                video = self.result(self.submit(format=fmt, start=134, end=136, layer="shade"))
                self.assertEqual((video["completed"], video["total"]), (2, 2))
                body, _ = self.request("GET", video["download"])
                info = subprocess.check_output([
                    "ffprobe", "-v", "error", "-show_streams", "-of", "json", "pipe:0",
                ], input=body)
                stream, = json.loads(info)["streams"]
                self.assertEqual(stream["codec_name"], codec)
                self.assertEqual(stream["pix_fmt"], pixels)
                self.assertEqual(stream["avg_frame_rate"], "60/1")
                self.assertEqual(stream["nb_frames"], "2")


if __name__ == "__main__":
    unittest.main()
