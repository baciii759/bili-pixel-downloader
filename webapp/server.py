from __future__ import annotations

import json
import logging
import os
import re
import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

from bilidownloader.core import (
    DEFAULT_QUALITY,
    QUALITY_PRESETS,
    DownloadCancelled,
    download_bilibili,
    humanize_error,
    normalize_url,
)
from webapp import __version__


PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"
ASSET_DIR = PROJECT_ROOT / "assets"
DATA_DIR = Path(os.environ.get("BILIDL_DATA_DIR", PROJECT_ROOT / "data")).expanduser().resolve()
COOKIE_FILE = Path(os.environ.get("BILIDL_COOKIE_FILE", "/opt/bilidl/data/cookies.txt"))
JOB_TTL_SECONDS = int(os.environ.get("BILIDL_JOB_TTL", "21600"))
MAX_JOBS = int(os.environ.get("BILIDL_MAX_JOBS", "20"))
MAX_REQUEST_BYTES = 64 * 1024

LOGGER = logging.getLogger("bilidl.web")
JOBS: dict[str, "Job"] = {}
JOBS_LOCK = threading.RLock()
DOWNLOAD_SLOT = threading.Semaphore(1)


STATIC_FILES = {
    "styles.css": ("text/css; charset=utf-8", 3600),
    "app.js": ("text/javascript; charset=utf-8", 3600),
    "fusion-pixel-12px-zh_hans.ttf": ("font/ttf", 86400),
    "icon.ico": ("image/x-icon", 86400),
}


@dataclass
class Job:
    job_id: str
    url: str
    quality: str
    status: str = "queued"
    percent: float = 0.0
    detail: str = "任务已进入队列。"
    title: str = ""
    filename: str = ""
    file_path: Path | None = None
    error: str = ""
    speed: float | None = None
    eta: int | None = None
    fragment_index: int | None = None
    fragment_count: int | None = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def public(self) -> dict[str, Any]:
        return {
            "id": self.job_id,
            "status": self.status,
            "percent": round(self.percent, 1),
            "detail": self.detail,
            "title": self.title,
            "filename": self.filename,
            "error": self.error,
            "speed": self.speed,
            "eta": self.eta,
            "fragment_index": self.fragment_index,
            "fragment_count": self.fragment_count,
            "download_url": f"api/jobs/{self.job_id}/file" if self.status == "completed" else "",
        }


def _update_job(job: Job, **changes: Any) -> None:
    with JOBS_LOCK:
        for key, value in changes.items():
            setattr(job, key, value)
        job.updated_at = time.time()


def _run_job(job: Job) -> None:
    with DOWNLOAD_SLOT:
        _update_job(
            job,
            status="downloading",
            detail="正在解析视频信息…",
            percent=0.0,
        )

        def on_progress(data: dict[str, Any]) -> None:
            if data.get("status") == "downloading":
                total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
                downloaded = data.get("downloaded_bytes") or 0
                percent = min(100.0, downloaded * 100 / total) if total else 0.0
                _update_job(
                    job,
                    status="downloading",
                    percent=percent,
                    detail="正在从哔哩哔哩下载数据…",
                    speed=data.get("speed"),
                    eta=data.get("eta"),
                    fragment_index=data.get("fragment_index"),
                    fragment_count=data.get("fragment_count"),
                )
            elif data.get("status") == "finished":
                _update_job(
                    job,
                    status="merging",
                    percent=100.0,
                    detail="下载完成，正在合并为 MP4 文件…",
                    speed=None,
                    eta=None,
                )

        try:
            result = download_bilibili(
                url=job.url,
                output_dir=DATA_DIR,
                quality=job.quality,
                cookie_file=COOKIE_FILE if COOKIE_FILE.is_file() else None,
                progress_callback=on_progress,
            )
            if result.file_path is None:
                raise RuntimeError("下载完成，但没有找到输出文件。")
            file_path = result.file_path.resolve()
            try:
                file_path.relative_to(DATA_DIR)
            except ValueError as exc:
                raise RuntimeError("输出文件路径不安全。") from exc
            _update_job(
                job,
                status="completed",
                percent=100.0,
                detail="文件已生成，可以直接下载。",
                title=result.title,
                filename=file_path.name,
                file_path=file_path,
                speed=None,
                eta=None,
            )
        except DownloadCancelled:
            _update_job(
                job,
                status="failed",
                detail="下载已取消。",
                error="下载已取消。",
            )
        except Exception as exc:
            message = humanize_error(exc)
            LOGGER.exception("Download job %s failed", job.job_id)
            _update_job(
                job,
                status="failed",
                detail="下载失败。",
                error=message,
                speed=None,
                eta=None,
            )


def _new_job(url: str, quality: str) -> Job:
    return Job(job_id=uuid.uuid4().hex, url=url, quality=quality)


def _cleanup_loop() -> None:
    while True:
        time.sleep(300)
        cutoff = time.time() - JOB_TTL_SECONDS
        remove_ids: list[str] = []
        with JOBS_LOCK:
            for job_id, job in list(JOBS.items()):
                if job.status in {"queued", "downloading", "merging"}:
                    continue
                if job.updated_at < cutoff:
                    remove_ids.append(job_id)
            for job_id in remove_ids:
                job = JOBS.pop(job_id, None)
                if job and job.file_path and job.file_path.exists():
                    try:
                        job.file_path.unlink()
                    except OSError:
                        LOGGER.warning("Could not remove expired file %s", job.file_path)
        for path in DATA_DIR.glob("*"):
            if (
                path.is_file()
                and path.resolve() != COOKIE_FILE.resolve()
                and path.stat().st_mtime < cutoff
            ):
                try:
                    path.unlink()
                except OSError:
                    LOGGER.warning("Could not remove stale file %s", path)


class BiliHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = f"BiliDL/{__version__}"

    def log_message(self, fmt: str, *args: Any) -> None:
        LOGGER.info("%s - %s", self.client_address[0], fmt % args)

    def _common_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; "
            "style-src 'self'; script-src 'self'; connect-src 'self'; "
            "base-uri 'none'; form-action 'self'; frame-ancestors 'self'",
        )

    def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._common_headers()
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _error(self, status: HTTPStatus, message: str) -> None:
        self._send_json(status, {"error": message})

    def _read_json(self) -> dict[str, Any]:
        content_type = self.headers.get("Content-Type", "")
        if "application/json" not in content_type:
            raise ValueError("请求格式必须是 JSON。")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("请求长度无效。") from exc
        if length <= 0 or length > MAX_REQUEST_BYTES:
            raise ValueError("请求内容为空或过大。")
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("请求内容不是有效 JSON。") from exc
        if not isinstance(payload, dict):
            raise ValueError("请求内容格式不正确。")
        return payload

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        try:
            path = urlsplit(self.path).path
            if path in {"", "/", "/index.html"}:
                self._serve_static_file(STATIC_DIR / "index.html", "text/html; charset=utf-8", 0)
                return
            if path.startswith("/static/"):
                name = path.removeprefix("/static/")
                self._serve_static(name)
                return
            if path == "/healthz":
                self._send_json(HTTPStatus.OK, {"ok": True, "version": __version__})
                return
            if path == "/api/config":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "version": __version__,
                        "default_quality": DEFAULT_QUALITY,
                        "qualities": list(QUALITY_PRESETS.keys()),
                        "job_ttl_seconds": JOB_TTL_SECONDS,
                    },
                )
                return
            match = re.fullmatch(r"/api/jobs/([0-9a-f]{32})(/file)?", path)
            if match:
                with JOBS_LOCK:
                    job = JOBS.get(match.group(1))
                if job is None:
                    self._error(HTTPStatus.NOT_FOUND, "任务不存在或已过期。")
                    return
                if match.group(2):
                    self._serve_job_file(job)
                else:
                    with JOBS_LOCK:
                        payload = job.public()
                    self._send_json(HTTPStatus.OK, payload)
                return
            self._error(HTTPStatus.NOT_FOUND, "页面不存在。")
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:
            LOGGER.exception("Unhandled GET error for %s", self.path)
            if not self.wfile.closed:
                try:
                    self._error(HTTPStatus.INTERNAL_SERVER_ERROR, "服务器内部错误。")
                except OSError:
                    pass

    def do_POST(self) -> None:
        try:
            path = urlsplit(self.path).path
            if path != "/api/jobs":
                self._error(HTTPStatus.NOT_FOUND, "接口不存在。")
                return
            try:
                payload = self._read_json()
                url = normalize_url(str(payload.get("url", "")))
                quality = str(payload.get("quality", DEFAULT_QUALITY))
                if quality not in QUALITY_PRESETS:
                    raise ValueError("不支持的画质选项。")
            except ValueError as exc:
                self._error(HTTPStatus.BAD_REQUEST, str(exc))
                return
            with JOBS_LOCK:
                active = sum(
                    1 for item in JOBS.values() if item.status in {"queued", "downloading", "merging"}
                )
                if active >= MAX_JOBS:
                    self._error(HTTPStatus.TOO_MANY_REQUESTS, "当前任务较多，请稍后再试。")
                    return
                job = _new_job(url, quality)
                JOBS[job.job_id] = job
            threading.Thread(target=_run_job, args=(job,), daemon=True).start()
            self._send_json(
                HTTPStatus.ACCEPTED,
                {"id": job.job_id, "status": job.status},
            )
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception:
            LOGGER.exception("Unhandled POST error for %s", self.path)
            if not self.wfile.closed:
                try:
                    self._error(HTTPStatus.INTERNAL_SERVER_ERROR, "服务器内部错误。")
                except OSError:
                    pass

    def _serve_static(self, name: str) -> None:
        if name not in STATIC_FILES:
            self._error(HTTPStatus.NOT_FOUND, "资源不存在。")
            return
        content_type, cache_seconds = STATIC_FILES[name]
        path = STATIC_DIR / name
        if name in {"fusion-pixel-12px-zh_hans.ttf", "icon.ico"}:
            path = ASSET_DIR / name
        self._serve_static_file(path, content_type, cache_seconds)

    def _serve_static_file(self, path: Path, content_type: str, cache_seconds: int) -> None:
        try:
            data = path.read_bytes()
        except OSError:
            self._error(HTTPStatus.NOT_FOUND, "资源不存在。")
            return
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if cache_seconds:
            self.send_header("Cache-Control", f"public, max-age={cache_seconds}")
        else:
            self.send_header("Cache-Control", "no-cache")
        self._common_headers()
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _serve_job_file(self, job: Job) -> None:
        with JOBS_LOCK:
            path = job.file_path
            filename = job.filename
            status = job.status
        if status != "completed" or path is None or not path.is_file():
            self._error(HTTPStatus.CONFLICT, "文件尚未生成或已过期。")
            return
        try:
            path.resolve().relative_to(DATA_DIR)
        except ValueError:
            self._error(HTTPStatus.FORBIDDEN, "文件路径无效。")
            return

        file_size = path.stat().st_size
        start = 0
        end = file_size - 1
        partial = False
        range_header = self.headers.get("Range")
        if range_header and range_header.startswith("bytes="):
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
            if match:
                first, last = match.groups()
                if first:
                    start = int(first)
                    end = int(last) if last else end
                elif last:
                    start = max(0, file_size - int(last))
                if start >= file_size or start > end:
                    self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    self.send_header("Content-Range", f"bytes */{file_size}")
                    self.send_header("Content-Length", "0")
                    self._common_headers()
                    self.end_headers()
                    return
                end = min(end, file_size - 1)
                partial = True

        length = end - start + 1
        self.send_response(HTTPStatus.PARTIAL_CONTENT if partial else HTTPStatus.OK)
        safe_ascii = re.sub(r"[^\x20-\x7e]", "_", filename).replace('"', "_")
        encoded_name = quote(filename)
        self.send_header(
            "Content-Disposition",
            f"attachment; filename=\"{safe_ascii}\"; filename*=UTF-8''{encoded_name}",
        )
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        if partial:
            self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
        self.send_header("Cache-Control", "private, no-store")
        self._common_headers()
        self.end_headers()
        if self.command == "HEAD":
            return
        with path.open("rb") as source:
            source.seek(start)
            remaining = length
            while remaining > 0:
                chunk = source.read(min(1024 * 1024, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if COOKIE_FILE.is_file():
        LOGGER.info("Using Bilibili cookies from %s", COOKIE_FILE)
    threading.Thread(target=_cleanup_loop, daemon=True).start()

    host = os.environ.get("BILIDL_HOST", "127.0.0.1")
    port = int(os.environ.get("BILIDL_PORT", "8091"))
    server = ThreadingHTTPServer((host, port), BiliHandler)
    LOGGER.info("BiliDL web %s listening on http://%s:%d", __version__, host, port)
    server.serve_forever()


if __name__ == "__main__":
    main()
