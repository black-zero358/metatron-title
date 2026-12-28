"""Loopback-only HTTP bridge to render.py. Run with uv run python -m tools.web_render."""

import argparse
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from collections import deque
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from bossfx.timeline import END, ORIGIN, START

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / ".work/web"
PAGES = "https://metatron-title.pages.dev"
KEEP = 30 * 60
MIN_FREE = 256 * 1024**2
TYPES = {
    ".wasm": "application/wasm", ".bin": "application/octet-stream",
    ".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript",
    ".svg": "image/svg+xml", ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8",
    ".mov": "video/quicktime", ".mp4": "video/mp4", ".png": "image/png", ".zip": "application/zip",
}
HELP = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>Metatron 本机渲染</title><h1>本机渲染服务已启动</h1>
<p>请在 <a href="https://metatron-title.pages.dev/">线上编辑器</a> 输入终端显示的配对码。</p>
<p>如需在本机打开编辑器，请按 Ctrl+C 停止服务，在项目目录运行 pnpm dev。</p></html>"""


class RequestError(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message


def options(data):
    """Translate only known JSON options. All paths and codec choices stay on the host."""
    flags = {
        "noSubtitle": (True, "--no-subtitle"),
        "lights": (False, "--no-lights"),
        "line": (False, "--no-line"),
        "burst": (False, "--no-burst"),
    }
    keys = {"format", "resolution", "layer", "title", "subtitle", "sharpness", "frame", "start", "end"}
    if not isinstance(data, dict) or data.keys() - keys - flags.keys():
        raise RequestError(400, "请仅传入支持的渲染参数")
    fmt, size = data.get("format"), data.get("resolution", "1080p")
    layer = data.get("layer", "title")
    if fmt not in ("png", "zip", "mov", "mp4") or size not in ("1080p", "4k"):
        raise RequestError(400, "不支持的格式或分辨率")
    if layer not in ("title", "caption", "shade", "both", "all"):
        raise RequestError(400, "不支持的图层")
    args = ["--resolution", size, "--layer", layer]
    for key in ("title", "subtitle"):
        if key in data:
            text = data[key]
            if (
                not isinstance(text, str) or len(text) > 64
                or re.search(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff]", text)
                or (key == "title" and not text.strip())
            ):
                raise RequestError(400, "主标题不能为空，主副标题各限 64 个单行字符")
            args.append(f"--{key}={text}")  # Even '--help' is literal text.
    for key, (enabled, flag) in flags.items():
        if key in data and type(data[key]) is not bool:
            raise RequestError(400, "效果开关须为布尔值")
        if data.get(key) is enabled:
            args.append(flag)
    sharpness = data.get("sharpness")
    if sharpness is not None:
        if type(sharpness) not in (int, float) or not 0 <= sharpness <= 2:
            raise RequestError(400, "锐度须在 0 至 2 之间")
        args.append(f"--sharpness={sharpness}")
    start, end = data.get("start", START), data.get("end", END)
    if type(start) is not int or type(end) is not int or not START <= start < end <= END:
        raise RequestError(400, f"帧范围须在 {START} 至 {END} 之间，结束帧不含")
    frame = data.get("frame")
    if "frame" in data and (type(frame) is not int or not START <= frame < END):
        raise RequestError(400, "单帧帧号无效")
    if fmt == "png":
        if frame is None:
            raise RequestError(400, "请指定单帧帧号")
        return args + ["--frame", str(frame)], 1, f"Frame-{ORIGIN + frame:05d}.png"
    return args + ["--start", str(start), "--end", str(end)], end - start, f"Metatron-{size}.{fmt}"


@dataclass
class Job:
    path: Path
    total: int
    id: str = field(default_factory=lambda: secrets.token_hex(16))
    download: str = field(default_factory=lambda: "/api/files/" + secrets.token_hex(24))
    status: str = "running"
    completed: int = 0
    error: str = ""
    since: float = field(default_factory=time.monotonic)
    readers: int = 0
    process: subprocess.Popen | None = None

    def info(self):
        result = dict(id=self.id, status=self.status, completed=self.completed, total=self.total)
        if self.status == "done":
            result.update(download=self.download, filename=self.path.name, size=self.path.stat().st_size)
        if self.error:
            result["error"] = self.error
        return result

    def stop(self, error=""):
        self.error = error
        self.status = "error" if error else "cancelled"
        # Terminate the encoder too, including while waiting for progress on stdout.
        proc = self.process
        if proc and proc.poll() is None:
            try:
                if os.name == "nt":
                    subprocess.run(
                        ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                        capture_output=True, timeout=5, check=True,
                    )
                else:
                    os.killpg(proc.pid, signal.SIGKILL)
            except (OSError, subprocess.SubprocessError):
                proc.kill()


class Server(ThreadingHTTPServer):
    daemon_threads = False  # Finish active file transfers before removing the temp directory.

    def __init__(self, port=4173, font=None, web=WEB, *, device="cpu", encoder="auto"):
        self.web, self.font = web, font
        self.device = device
        self.encoder = "x264" if device == "cpu" and encoder == "auto" else encoder
        self.token = secrets.token_urlsafe(24)
        self.lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(16)
        self.jobs = {}
        self.active = None
        self.worker = None
        web.mkdir(parents=True, exist_ok=True)
        self.work = tempfile.TemporaryDirectory(prefix="renders-", dir=web)
        super().__init__(("127.0.0.1", port), Handler)
        self.origin = f"http://127.0.0.1:{self.server_port}"

    def process_request(self, request, address):
        if self.slots.acquire(blocking=False):
            super().process_request(request, address)
        else:
            self.shutdown_request(request)

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    def start(self, data):
        args, total, filename = options(data)
        with self.lock:
            if self.active:
                raise RequestError(409, "本机正在渲染，请等候上一个任务结束")
            if shutil.disk_usage(self.web).free < MIN_FREE:
                raise RequestError(507, "本机磁盘剩余空间不足")
            if len(self.jobs) >= 32:
                self.discard(next((j for j in self.jobs.values() if not j.readers), None))
                if len(self.jobs) >= 32:
                    raise RequestError(409, "正在下载的文件过多")
            path = Path(tempfile.mkdtemp(dir=self.work.name)) / filename
            job = Job(path, total)
            args += ["--device", self.device, "--encoder", self.encoder]
            if self.font:
                args.append(f"--font={self.font}")
            if path.suffix == ".zip":
                args += ["--png-dir", str(path.parent / "frames")]
            else:
                args += ["--output", str(path)]
            self.active = self.jobs[job.id] = job
            self.worker = threading.Thread(target=self.render, args=(job, args))
            self.worker.start()
            return job.info()

    def render(self, job, args):
        success = False
        try:
            cmd = [sys.executable, str(ROOT / "render.py"), *args]
            with self.lock:
                if job.status != "running":
                    return
                job.process = subprocess.Popen(
                    cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                    start_new_session=os.name != "nt",
                )
            with job.process as proc:
                output = deque(maxlen=24)
                for line in proc.stdout:
                    output.append(line)
                    match = re.match(r"^F-?\d+\s+(\d+)/\d+", line)
                    if match:
                        with self.lock:
                            job.completed = int(match[1])
                if proc.wait() and job.status == "running":
                    print("".join(output), file=sys.stderr, flush=True)
                    raise RuntimeError("render.py failed")
            if job.status == "running" and job.path.suffix == ".zip":
                frames = job.path.parent / "frames"
                with zipfile.ZipFile(job.path, "w") as archive:
                    for image in sorted(frames.glob("*.png")):
                        if job.status != "running":
                            return
                        archive.write(image, image.name)
                        image.unlink()
                    if len(archive.filelist) != job.total:
                        raise RuntimeError("PNG 序列不完整")
                frames.rmdir()
            success = job.status == "running" and job.path.stat().st_size > 0
        except Exception as exc:
            print(f"本机渲染出错 {exc}", file=sys.stderr, flush=True)
        finally:
            with self.lock:
                if success and job.status == "running":
                    job.status = "done"
                    job.completed = job.total
                elif job.status == "running":
                    job.stop("渲染失败，请在本机终端检查字体、FFmpeg 和磁盘空间")
                if job.status != "done":
                    # Preserve the reason for polling clients, never the partial output.
                    shutil.rmtree(job.path.parent, ignore_errors=True)
                job.process = None
                self.active = None
                job.since = time.monotonic()

    def discard(self, job):
        if job and not job.readers:
            shutil.rmtree(job.path.parent, ignore_errors=True)
            self.jobs.pop(job.id, None)

    def service_actions(self):
        with self.lock:
            for job in list(self.jobs.values()):
                elapsed = time.monotonic() - job.since
                if job is self.active:
                    if job.status == "running" and elapsed > 7200:
                        job.stop("渲染超时")
                    elif job.status == "running" and shutil.disk_usage(self.web).free < MIN_FREE:
                        job.stop("本机磁盘剩余空间不足")
                elif elapsed > KEEP:
                    self.discard(job)

    def server_close(self):
        super().server_close()
        with self.lock:
            if self.active:
                self.active.stop()
        if self.worker:
            self.worker.join()
        self.work.cleanup()


class Handler(BaseHTTPRequestHandler):
    timeout = 20

    def log_message(self, *args):
        pass  # Download URLs are short-lived bearer capabilities.

    def send(self, code, size, mime, filename=None):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Vary", "Origin")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        if self.cors:
            self.send_header("Access-Control-Allow-Origin", PAGES)
            if self.command == "OPTIONS":
                self.send_header("Access-Control-Allow-Methods", "GET, HEAD, POST, DELETE")
                self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
                self.send_header("Access-Control-Allow-Private-Network", "true")
        self.end_headers()

    def respond(self, code, data):
        content = json.dumps(data, ensure_ascii=False).encode()
        self.send(code, len(content), "application/json; charset=utf-8")
        if self.command != "HEAD":
            self.wfile.write(content)

    def file(self, path, download=False):
        mime = TYPES.get(path.suffix, "application/octet-stream")
        with path.open("rb") as src:
            self.send(200, os.fstat(src.fileno()).st_size, mime, path.name if download else None)
            if self.command != "HEAD":
                shutil.copyfileobj(src, self.wfile, length=512 * 1024)

    def static(self, url):
        name = url[1:] or "index.html"
        manifest = self.server.web / "public.json"
        if url == "/" and not manifest.exists():
            body = HELP.encode()
            self.send(200, len(body), "text/html; charset=utf-8")
            if self.command != "HEAD":
                self.wfile.write(body)
            return
        path = self.server.web / "dist" / name
        if (
            not re.fullmatch(r"[\w.-]+", name) or not manifest.is_file()
            or name not in json.loads(manifest.read_text("utf-8"))
            or path.is_symlink() or not path.is_file()
        ):
            raise RequestError(404, "资源不存在")
        self.file(path)

    def download(self, url):
        server = self.server
        with server.lock:
            job = next((j for j in server.jobs.values() if j.download == url), None)
            if not job or job.status != "done":
                raise RequestError(404, "下载链接无效或已过期")
            job.readers += 1
        try:
            self.file(job.path, download=True)
        finally:
            with server.lock:
                job.readers -= 1
                if job.status == "cancelled":
                    server.discard(job)

    def payload(self):
        if (
            self.headers.get_content_type() != "application/json" or "Transfer-Encoding" in self.headers
            or len(self.headers.get_all("Content-Type", [])) != 1
        ):
            raise RequestError(415, "请使用 application/json")
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"[0-9]{1,6}", length) or len(self.headers.get_all("Content-Length")) != 1:
            raise RequestError(400, "请求长度无效")
        if int(length) > 8192:
            raise RequestError(413, "请求过大")
        try:
            return json.loads(self.rfile.read(int(length)).decode("utf-8"))
        except (ValueError, RecursionError):
            raise RequestError(400, "请求 JSON 无效") from None

    def route(self):
        server = self.server
        read = self.command in ("GET", "HEAD")
        origin = self.headers.get("Origin")
        if self.headers.get_all("Host") != [f"127.0.0.1:{server.server_port}"]:
            raise RequestError(403, "请使用本机服务地址")
        if origin not in (None, server.origin, PAGES) or len(self.headers.get_all("Origin", [])) > 1:
            raise RequestError(403, "不允许此站点访问")
        url = self.path.partition("?")[0]
        if not url.startswith("/api/"):
            if not read or not url.startswith("/"):
                raise RequestError(404, "资源不存在")
            return self.static(url)
        self.cors = origin == PAGES
        if self.command == "OPTIONS" and origin:
            return self.send(204, 0, "text/plain")
        if read and url.startswith("/api/files/"):
            return self.download(url)
        if self.cors:
            auth = self.headers.get("Authorization", "").encode()
            if not secrets.compare_digest(auth, f"Bearer {server.token}".encode()):
                raise RequestError(401, "请输入本机终端显示的配对码")
        elif not origin and (not read or self.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site")):
            raise RequestError(403, "缺少本机来源")
        if read and url == "/api/status":
            font = server.font.name if server.font else None
            return self.respond(200, dict(
                version=1, busy=server.active is not None, font=font,
                device=server.device, encoder=server.encoder,
            ))
        if self.command == "POST" and url == "/api/jobs":
            return self.respond(202, server.start(self.payload()))
        if url.startswith("/api/jobs/") and (read or self.command == "DELETE"):
            worker = None
            with server.lock:
                job = server.jobs.get(url.removeprefix("/api/jobs/"))
                if not job:
                    raise RequestError(404, "任务不存在或已过期")
                if not read:
                    job.stop()
                    if job is server.active:
                        worker = server.worker
                    else:
                        server.discard(job)
                result = job.info()
            if worker:
                worker.join(timeout=5)
            return self.respond(200, result)
        raise RequestError(404, "接口不存在")

    def dispatch(self):
        self.cors = False
        try:
            self.route()
        except RequestError as exc:
            self.respond(exc.code, {"error": exc.message})
        except (ConnectionError, TimeoutError):
            pass
        except (OSError, json.JSONDecodeError):
            self.respond(500, {"error": "本机文件读写失败"})

    do_GET = do_HEAD = do_POST = do_DELETE = do_OPTIONS = dispatch


def main():
    if os.name == "nt":
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Metatron 本机渲染服务")
    parser.add_argument("--port", type=int, default=4173)
    parser.add_argument("--font", type=Path, help="指定 render.py 使用的本机字体文件")
    parser.add_argument("--device", choices=("cpu", "auto", "cuda"), default="cpu",
                        help="计算设备，默认使用 CPU")
    parser.add_argument("--encoder", choices=("auto", "x264", "nvenc"), default="auto",
                        help="MP4 编码器，CPU 默认使用 x264")
    args = parser.parse_args()
    if args.font and not args.font.is_file():
        parser.error("指定的本机字体不存在")
    if not 0 <= args.port <= 65535:
        parser.error("端口无效")
    font = args.font.resolve() if args.font else None
    with Server(args.port, font, device=args.device, encoder=args.encoder) as server:
        print(f"{server.origin}/", flush=True)
        print(f"Pages token: {server.token}", flush=True)
        print(f"仅在 {PAGES}/ 输入上方配对码。按 Ctrl+C 退出。", flush=True)
        if not (WEB / "public.json").exists():
            print("本机网页尚未构建，退出后运行 pnpm dev 可启动本地编辑器。", flush=True)
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
