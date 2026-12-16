"""字幕检测、SRT 构建、翻译输出解析等纯函数测试。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402
from app.languages import (  # noqa: E402
    cjk_ratio, decode_subtitle_bytes, find_chinese_subtitle, subtitle_file_is_chinese,
    subtitle_rest_is_chinese, text_is_chinese,
)
from app.subtitle import (  # noqa: E402
    Segment, build_srt, clean_line, format_timestamp, strip_translation_noise,
)


class TestChineseSubtitleDetection:
    def test_tagged_chinese_subtitles(self):
        settings = Settings()
        for name in ["movie.zh.srt", "movie.chs.srt", "movie.chi.ass", "movie.zh-CN.srt",
                     "movie.zh_CN.srt", "movie.zh-Hans.vtt", "movie.chs&eng.srt", "movie.简体.srt"]:
            names = ["movie.mkv", name]
            found = find_chinese_subtitle("/tmp", "movie", names, settings)
            assert found is not None, name
            assert found[0].endswith(name) and found[1] == "tagged", name

    def test_english_subtitle_not_matched(self, tmp_path):
        (tmp_path / "movie.en.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nHello world\n", encoding="utf-8")
        settings = Settings()
        names = ["movie.mkv", "movie.en.srt", "movie.eng.ass"]
        assert find_chinese_subtitle(str(tmp_path), "movie", names, settings) is None

    def test_untagged_english_not_matched(self, tmp_path):
        (tmp_path / "movie.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nHello world, this is English.\n", encoding="utf-8")
        settings = Settings()
        assert find_chinese_subtitle(str(tmp_path), "movie", ["movie.mkv", "movie.srt"], settings) is None

    def test_untagged_chinese_content_detected(self, tmp_path):
        (tmp_path / "movie.srt").write_text(
            "1\n00:00:01,000 --> 00:00:03,000\n你好，世界！今天天气不错。\n\n2\n00:00:04,000 --> 00:00:06,000\n我们出发吧。\n",
            encoding="utf-8",
        )
        settings = Settings()
        found = find_chinese_subtitle(str(tmp_path), "movie", ["movie.mkv", "movie.srt"], settings)
        assert found is not None
        assert found[0].endswith("movie.srt") and found[1] == "content"

    def test_gbk_encoded_chinese_detected(self, tmp_path):
        content = "1\n00:00:01,000 --> 00:00:02,000\n中文字幕测试\n"
        (tmp_path / "movie.srt").write_bytes(content.encode("gb18030"))
        assert subtitle_file_is_chinese(tmp_path / "movie.srt") is True

    def test_ass_dialogue_chinese_detected(self, tmp_path):
        ass = (
            "[Script Info]\nTitle: test\n\n[Events]\n"
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
            "Dialogue: 0,0:00:01.00,0:00:03.00,Default,,0,0,0,,{\\an8}这是中文字幕\n"
        )
        (tmp_path / "movie.ass").write_text(ass, encoding="utf-8")
        settings = Settings()
        found = find_chinese_subtitle(str(tmp_path), "movie", ["movie.mkv", "movie.ass"], settings)
        assert found is not None and found[1] == "content"

    def test_similar_stem_not_matched(self, tmp_path):
        (tmp_path / "movie2.zh.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\n你好\n", encoding="utf-8")
        settings = Settings()
        assert find_chinese_subtitle(str(tmp_path), "movie", ["movie.mkv", "movie2.zh.srt"], settings) is None

    def test_rest_tokens(self):
        assert subtitle_rest_is_chinese("zh")[0] is True
        assert subtitle_rest_is_chinese("zh-CN")[0] is True
        assert subtitle_rest_is_chinese("chs&eng")[0] is True
        assert subtitle_rest_is_chinese("en") == (False, True)
        assert subtitle_rest_is_chinese("2024.forced") == (False, False)
        assert subtitle_rest_is_chinese("") == (False, False)

    def test_cjk_ratio_and_threshold(self):
        assert cjk_ratio("Hello world") == 0.0
        assert cjk_ratio("你好 world") == pytest.approx(2 / 7)
        assert text_is_chinese("1\n00:00:01,000 --> 00:00:02,000\n<i>你好</i>\n")
        assert not text_is_chinese("1\n00:00:01,000 --> 00:00:02,000\nHello there</i>\n")

    def test_decode_fallbacks(self):
        assert decode_subtitle_bytes("你好".encode("utf-8-sig")) == "你好"
        assert decode_subtitle_bytes("你好".encode("utf-16")) == "你好"
        assert decode_subtitle_bytes("你好".encode("gb18030")) == "你好"


class TestSrtBuilding:
    def test_format_timestamp(self):
        assert format_timestamp(0) == "00:00:00,000"
        assert format_timestamp(3661.5) == "01:01:01,500"
        assert format_timestamp(59.9996) == "00:01:00,000"
        assert format_timestamp(-3) == "00:00:00,000"

    def test_build_basic(self):
        srt = build_srt([
            Segment(1.0, 2.5, " Hello   world "),
            Segment(3.0, 4.0, "Second", translated="第二句"),
        ])
        assert srt == (
            "1\n00:00:01,000 --> 00:00:02,500\nHello world\n\n"
            "2\n00:00:03,000 --> 00:00:04,000\n第二句\n"
        )

    def test_bilingual(self):
        srt = build_srt([Segment(0, 1.2, "Hello", translated="你好")], bilingual=True)
        assert "Hello\n你好\n" in srt

    def test_zero_length_and_overlap_fixed(self):
        srt = build_srt([
            Segment(1.0, 1.0, "a"),
            Segment(1.0, 5.0, "b"),
            Segment(3.0, 4.0, "c"),
        ])
        blocks = srt.strip().split("\n\n")
        assert blocks[0].splitlines()[1] == "00:00:01,000 --> 00:00:01,500"
        # 第三条被 clamp 到原第二条开始之后，不与前面倒序
        assert blocks[2].splitlines()[1].startswith("00:00:03,000 --> 00:00:04,000")
        lines = [b.splitlines()[2] for b in blocks]
        assert lines == ["a", "b", "c"]

    def test_skip_empty_and_no_translation_fallback(self):
        srt = build_srt([
            Segment(0, 1, "   "),
            Segment(1, 2, "source", translated=None),
        ])
        assert srt.strip().splitlines()[2] == "source"

    def test_unsorted_input_sorted(self):
        srt = build_srt([Segment(5, 6, "later"), Segment(1, 2, "first")])
        assert srt.index("first") < srt.index("later")

    def test_clean_helpers(self):
        assert clean_line("  a\n b  ") == "a b"
        assert strip_translation_noise("译文：你好") == "你好"
        assert strip_translation_noise("[3] 你好") == "你好"
