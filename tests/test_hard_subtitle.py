"""硬字幕抽帧 OCR 判定逻辑测试。"""

from __future__ import annotations

from app import hard_subtitle as hb


def test_sample_timestamps_evenly_spread_and_skip_intro_outro():
    stamps = hb.sample_timestamps(1000)
    assert len(stamps) == hb.SAMPLE_COUNT
    assert stamps == sorted(stamps)
    assert stamps[0] == 80.0 and stamps[-1] == 880.0
    assert hb.sample_timestamps(0) == []
    short = hb.sample_timestamps(10)
    assert len(short) == 3 and all(0 <= t <= 10 for t in short)
    assert hb.sample_timestamps(60)[0] > 0


def test_looks_like_chinese_subtitles_accepts_chinese_frames():
    frames = [["我的职责就是当人类遭遇灾难的时候代人受过"], [], ["住手啊！"], [], [], ["谢谢你"], [], []]
    assert hb.looks_like_chinese_subtitles(frames) is True


def test_looks_like_chinese_subtitles_rejects_japanese_kana_subtitles():
    frames = [
        ["こんにちは、元気ですか"], ["ありがとうございました"], [],
        ["これは何ですか"], [], ["わかりました"], [], [],
    ]
    assert hb.looks_like_chinese_subtitles(frames) is False


def test_looks_like_chinese_subtitles_requires_multiple_frames_for_long_video():
    frames = [[], [], ["中文字幕"], [], [], [], [], []]
    assert hb.looks_like_chinese_subtitles(frames) is False
    short = [[], ["中文字幕"], []]
    assert hb.looks_like_chinese_subtitles(short) is True


def test_looks_like_chinese_subtitles_tolerates_single_japanese_sign_frame():
    frames = [
        ["我的职责就是当人类遭遇灾难的时候代人受过"], ["「夏目友人帳」の製作委員会"],
        [], ["住手啊！"], ["谢谢你"], [], ["不要过来"], [],
    ]
    assert hb.looks_like_chinese_subtitles(frames) is True


def test_pick_speech_timestamps_prefers_dialogue_middles():
    segments = [(0.0, 30.0), (100.0, 104.0), (200.0, 210.0), (400.0, 404.0), (1500.0, 1600.0)]
    picked = hb.pick_speech_timestamps(segments, 1000)
    # 窗口 80-880 秒：0-30 与 1500+ 被裁掉，100-104 等片段取中点
    assert picked == [102.0, 205.0, 402.0]
    assert hb.pick_speech_timestamps([], 1000) == []
    assert hb.pick_speech_timestamps([(0.0, 5.0)], 10) == [2.75]


def test_pick_speech_timestamps_spreads_over_many_segments():
    segments = [(100.0 + i * 20.0, 104.0 + i * 20.0) for i in range(20)]
    picked = hb.pick_speech_timestamps(segments, 1000)
    assert len(picked) == hb.SAMPLE_COUNT
    assert picked == sorted(picked)
    assert picked[0] == 102.0 and picked[-1] == 482.0


def test_cached_probe_result():
    fp = "123:456"
    assert hb.cached_probe_result(hb.probe_cache_value(fp, True), fp) is True
    assert hb.cached_probe_result(hb.probe_cache_value(fp, False), fp) is False
    assert hb.cached_probe_result(f"{fp}|no", fp) is None
    assert hb.cached_probe_result(f"{fp}|zh", fp) is True
    assert hb.cached_probe_result(f"{fp}|zh", "999:1") is None
    assert hb.cached_probe_result("", fp) is None
    assert hb.cached_probe_result(f"{hb.PROBE_VERSION}|{fp}|bad", fp) is None


def test_has_chinese_hard_subtitle_runs_ocr(monkeypatch):
    monkeypatch.setattr(hb, "ocr_available", lambda: True)
    monkeypatch.setattr(hb, "speech_segments", lambda path: [])
    monkeypatch.setattr(hb, "_extract_crop", lambda video, ts, timeout=10: b"img")
    outputs = iter([
        ["我的职责就是当人类遭遇灾难的时候代人受过"], [], ["住手啊！"],
        [], ["谢谢你"], [], [], [],
    ])
    monkeypatch.setattr(hb, "_ocr_image", lambda data: next(outputs))
    assert hb.has_chinese_hard_subtitle("/fake/video.mkv", duration=1000) is True


def test_has_chinese_hard_subtitle_samples_speech_segments(monkeypatch):
    monkeypatch.setattr(hb, "ocr_available", lambda: True)
    monkeypatch.setattr(
        hb, "speech_segments",
        lambda path: [(100.0, 104.0), (200.0, 210.0), (300.0, 304.0)],
    )
    used: list[float] = []

    def extract(video, ts, timeout=10):
        used.append(ts)
        return b"img"

    outputs = iter([[], ["会首大人"], ["听得到吗"]])
    monkeypatch.setattr(hb, "_extract_crop", extract)
    monkeypatch.setattr(hb, "_ocr_image", lambda data: next(outputs))
    assert hb.has_chinese_hard_subtitle("/fake/video.mkv", duration=1000) is True
    assert used == [102.0, 205.0, 302.0]


def test_has_chinese_hard_subtitle_returns_false_on_failed_frames(monkeypatch):
    monkeypatch.setattr(hb, "ocr_available", lambda: True)
    monkeypatch.setattr(hb, "speech_segments", lambda path: [])
    monkeypatch.setattr(hb, "_extract_crop", lambda video, ts, timeout=10: None)
    called = []
    monkeypatch.setattr(hb, "_ocr_image", lambda data: called.append(data) or [])
    assert hb.has_chinese_hard_subtitle("/fake/video.mkv", duration=1000) is False
    assert called == []


def test_has_chinese_hard_subtitle_unavailable_without_rapidocr(monkeypatch):
    monkeypatch.setattr(hb, "ocr_available", lambda: False)
    assert hb.has_chinese_hard_subtitle("/fake/video.mkv", duration=1000) is False


def test_hard_subtitle_setting_defaults_on_and_env_override():
    from app.config import Settings, env_overrides

    assert Settings().hard_subtitle_detect is True
    assert env_overrides({"SUBHARBOR_HARD_SUBTITLE_DETECT": "false"})["hard_subtitle_detect"] is False
