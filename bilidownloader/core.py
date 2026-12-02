from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

import yt_dlp
from imageio_ffmpeg import get_ffmpeg_exe
from yt_dlp.utils import DownloadError


class DownloadCancelled(Exception):
    """Raised when the user cancels an active download."""


@dataclass(frozen=True)
class QualityPreset:
    label: str
    max_height: int | None
    audio_only: bool = False


QUALITY_PRESETS: dict[str, QualityPreset] = {
    "1080P MP4（兼容优先）": QualityPreset("1080P MP4（兼容优先）", 1080),
    "最高兼容画质": QualityPreset("最高兼容画质", None),
    "720P MP4": QualityPreset("720P MP4", 720),
    "480P MP4": QualityPreset("480P MP4", 480),
    "仅音频 MP3": QualityPreset("仅音频 MP3", None, audio_only=True),
}

DEFAULT_QUALITY = "1080P MP4（兼容优先）"

COOKIE_BROWSERS = {
    "Edge 浏览器": "edge",
    "Chrome 浏览器": "chrome",
    "Firefox 浏览器": "firefox",
}

_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)
_VIDEO_ID_RE = re.compile(r"^(?:BV[0-9A-Za-z]{10}|av\d+)$", re.IGNORECASE)
_TRAILING_PUNCTUATION = ",.;:!?)]}>，。；：！？）】》」』"


@dataclass(frozen=True)
class DownloadResult:
    title: str
    file_path: Path | None
    output_dir: Path


def default_download_dir() -> Path:
    return Path.home() / "Downloads" / "Bilibili"


def normalize_url(raw: str) -> str:
    """Extract and validate a Bilibili URL from a raw link or share text."""
    text = (raw or "").strip()
    if not text:
        raise ValueError("请先粘贴 B 站视频链接。")

    if _VIDEO_ID_RE.fullmatch(text):
        return f"https://www.bilibili.com/video/{text}"

    match = _URL_RE.search(text)
    if not match:
        raise ValueError("没有识别到有效链接，请粘贴完整的 http/https 视频地址。")

    url = match.group(0).rstrip(_TRAILING_PUNCTUATION)
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    is_bilibili = host == "bilibili.com" or host.endswith(".bilibili.com")
    is_short_link = host == "b23.tv" or host.endswith(".b23.tv")
    if not (is_bilibili or is_short_link):
        raise ValueError("这个链接不是 B 站地址，请检查后再试。")
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError("链接格式不正确，请使用 http 或 https 地址。")
    return url


def build_format_spec(preset: QualityPreset) -> str:
    """Select separate video/audio streams so they can be merged reliably."""
    if preset.audio_only:
        return "bestaudio[acodec^=mp4a]/bestaudio/best"
    return "bestvideo*+bestaudio/best"


def build_format_sort(preset: QualityPreset) -> list[str]:
    """Rank streams by compatibility first, then by the requested resolution."""
    if preset.audio_only:
        return ["abr", "acodec:aac"]
    if preset.max_height:
        return [f"res:{preset.max_height}", "vcodec:h264", "acodec:aac"]
    return ["vcodec:h264", "res", "acodec:aac"]


def humanize_error(error: BaseException | str) -> str:
    message = str(error)
    lower = message.lower()
    if isinstance(error, DownloadCancelled) or "downloadcancelled" in lower:
        return "下载已取消。"
    if "unsupported url" in lower:
        return "暂不支持这个链接，请确认它是 B 站普通视频地址。"
    if "ffmpeg" in lower and ("not found" in lower or "unable" in lower):
        return "音视频合并组件不可用，请重新运行安装脚本。"
    if any(word in lower for word in ("login", "sign in", "premium", "vip")):
        return "该视频需要登录或会员权限，请在“登录状态”中选择已登录的浏览器。"
    if any(word in lower for word in ("private", "not available", "unavailable")):
        return "视频不可用，可能已删除、设为私密或限制地区。"
    if "403" in lower or "412" in lower:
        return "B 站拒绝了本次请求，请稍后重试，或选择已登录的浏览器。"
    if "timed out" in lower or "timeout" in lower:
        return "连接超时，请检查网络后重试。"
    if "no space" in lower or "disk" in lower:
        return "磁盘空间不足，请更换保存位置。"
    cleaned = re.sub(r"\x1b\[[0-9;]*m", "", message).strip()
    return cleaned[:500] if cleaned else "下载失败，请稍后重试。"


def _is_temp_file(path: Path) -> bool:
    return path.suffix.lower() in {".part", ".ytdl", ".temp"} or path.name.endswith(".part")


def _find_final_file(info: dict[str, Any], output_dir: Path, started_at: float) -> Path | None:
    candidates: list[Path] = []
    for item in info.get("requested_downloads") or []:
        value = item.get("filepath") or item.get("_filename")
        if value:
            candidates.append(Path(value))
    for key in ("filepath", "_filename"):
        if info.get(key):
            candidates.append(Path(info[key]))

    for candidate in candidates:
        if candidate.exists() and candidate.is_file() and not _is_temp_file(candidate):
            return candidate

    try:
        recent = [
            path
            for path in output_dir.iterdir()
            if path.is_file()
            and not _is_temp_file(path)
            and path.stat().st_mtime >= started_at - 3
        ]
    except OSError:
        return None
    if not recent:
        return None
    return max(recent, key=lambda path: path.stat().st_mtime)


def _extract_title(info: dict[str, Any]) -> str:
    title = info.get("title") or "B 站视频"
    uploader = info.get("uploader") or info.get("channel")
    return f"{title}（{uploader}）" if uploader else str(title)


def download_bilibili(
    url: str,
    output_dir: str | Path,
    quality: str = DEFAULT_QUALITY,
    cookie_browser: str | None = None,
    cookie_file: str | Path | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> DownloadResult:
    normalized_url = normalize_url(url)
    destination = Path(output_dir).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    preset = QUALITY_PRESETS.get(quality, QUALITY_PRESETS[DEFAULT_QUALITY])

    def progress_hook(data: dict[str, Any]) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise DownloadCancelled()
        if progress_callback is not None:
            progress_callback(data)

    options: dict[str, Any] = {
        "format": build_format_spec(preset),
        "format_sort": build_format_sort(preset),
        "outtmpl": str(destination / "%(title)s [%(id)s].%(ext)s"),
        "ffmpeg_location": get_ffmpeg_exe(),
        "merge_output_format": "mp4",
        "windowsfilenames": True,
        "trim_file_name": 160,
        "noplaylist": True,
        "prefer_ffmpeg": True,
        "quiet": True,
        "noprogress": True,
        "no_warnings": True,
        "no_color": True,
        "retries": 10,
        "fragment_retries": 10,
        "concurrent_fragment_downloads": 4,
        "socket_timeout": 30,
        "progress_hooks": [progress_hook],
    }
    if cookie_file:
        options["cookiefile"] = str(Path(cookie_file).expanduser().resolve())
    elif cookie_browser:
        options["cookiesfrombrowser"] = (cookie_browser,)

    if preset.audio_only:
        options["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ]

    started_at = time.time()
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(normalized_url, download=True)
            if info is None:
                raise DownloadError("没有获取到视频信息。")
            return DownloadResult(
                title=_extract_title(info),
                file_path=_find_final_file(info, destination, started_at),
                output_dir=destination,
            )
    except DownloadCancelled:
        raise
    except Exception as exc:
        if cancel_event is not None and cancel_event.is_set():
            raise DownloadCancelled() from exc
        raise RuntimeError(humanize_error(exc)) from exc
