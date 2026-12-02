from __future__ import annotations

import argparse
import sys

from .core import (
    DEFAULT_QUALITY,
    QUALITY_PRESETS,
    DownloadCancelled,
    default_download_dir,
    download_bilibili,
    humanize_error,
)


def _format_size(value: float | None) -> str:
    if not value:
        return "0 B"
    size = float(value)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.1f} {unit}"
        size /= 1024
    return "0 B"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="下载 B 站视频并保存为可直接播放的 MP4。")
    parser.add_argument("url", help="B 站视频链接、b23.tv 短链或 BV 号")
    parser.add_argument("-o", "--output", default=str(default_download_dir()), help="保存目录")
    parser.add_argument(
        "-q",
        "--quality",
        choices=list(QUALITY_PRESETS.keys()),
        default=DEFAULT_QUALITY,
        help="画质，默认 1080P MP4",
    )
    parser.add_argument(
        "--cookies-from-browser",
        choices=["edge", "chrome", "firefox"],
        help="读取已登录浏览器的 Cookie（下载高清画质时通常需要）",
    )
    parser.add_argument("--cookies", help="cookies.txt 文件路径")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    last_percent = -1

    def report(data: dict[str, object]) -> None:
        nonlocal last_percent
        if data.get("status") != "downloading":
            return
        total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
        downloaded = data.get("downloaded_bytes") or 0
        percent = int(float(downloaded) * 100 / float(total)) if total else 0
        if percent == last_percent:
            return
        last_percent = percent
        speed = data.get("speed")
        speed_text = f"{_format_size(float(speed))}/s" if speed else "..."
        print(f"\r下载中 {percent:3d}%  {speed_text}   ", end="", flush=True)

    try:
        result = download_bilibili(
            url=args.url,
            output_dir=args.output,
            quality=args.quality,
            cookie_browser=args.cookies_from_browser,
            cookie_file=args.cookies,
            progress_callback=report,
        )
    except DownloadCancelled:
        print("\n下载已取消。")
        return 130
    except Exception as exc:
        print(f"\n下载失败：{humanize_error(exc)}", file=sys.stderr)
        return 1

    print("\n完成")
    print(f"标题：{result.title}")
    print(f"位置：{result.file_path or result.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
