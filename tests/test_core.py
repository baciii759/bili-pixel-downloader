from __future__ import annotations

import unittest

from bilidownloader.core import (
    QUALITY_PRESETS,
    build_format_sort,
    build_format_spec,
    humanize_error,
    normalize_url,
)


class NormalizeUrlTests(unittest.TestCase):
    def test_accepts_plain_bilibili_url(self) -> None:
        self.assertEqual(
            normalize_url("https://www.bilibili.com/video/BV1GJ411x7h7/"),
            "https://www.bilibili.com/video/BV1GJ411x7h7/",
        )

    def test_accepts_short_link(self) -> None:
        self.assertEqual(normalize_url("https://b23.tv/abc123"), "https://b23.tv/abc123")

    def test_extracts_url_from_share_text(self) -> None:
        text = "【视频标题】 https://b23.tv/abc123?share_source=copy_web 复制打开"
        self.assertEqual(normalize_url(text), "https://b23.tv/abc123?share_source=copy_web")

    def test_accepts_bvid_and_av_number(self) -> None:
        self.assertEqual(
            normalize_url("BV1GJ411x7h7"),
            "https://www.bilibili.com/video/BV1GJ411x7h7",
        )
        self.assertEqual(
            normalize_url("av170001"),
            "https://www.bilibili.com/video/av170001",
        )

    def test_rejects_non_bilibili_url(self) -> None:
        with self.assertRaises(ValueError):
            normalize_url("https://example.com/video/123")

    def test_rejects_empty_text(self) -> None:
        with self.assertRaises(ValueError):
            normalize_url("   ")


class FormatTests(unittest.TestCase):
    def test_video_prefers_h264_and_aac(self) -> None:
        preset = QUALITY_PRESETS["1080P MP4（兼容优先）"]
        sorting = build_format_sort(preset)
        self.assertIn("res:1080", sorting)
        self.assertIn("vcodec:h264", sorting)
        self.assertIn("acodec:aac", sorting)
        self.assertIn("bestvideo*+bestaudio", build_format_spec(preset))

    def test_audio_uses_audio_format(self) -> None:
        preset = QUALITY_PRESETS["仅音频 MP3"]
        spec = build_format_spec(preset)
        self.assertTrue(spec.startswith("bestaudio"))
        self.assertIn("abr", build_format_sort(preset))


class ErrorMessageTests(unittest.TestCase):
    def test_explains_login_requirement(self) -> None:
        message = humanize_error("ERROR: Login required to access this video")
        self.assertIn("登录", message)

    def test_removes_terminal_colors(self) -> None:
        message = humanize_error("\x1b[31mnetwork error\x1b[0m")
        self.assertEqual(message, "network error")


if __name__ == "__main__":
    unittest.main()
