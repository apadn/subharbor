"""媒体扫描与增量入队测试。"""

from __future__ import annotations

import os
import time
from pathlib import Path

from app import db
from app.scanner import LibraryScanner
from tests.conftest import Env, write_video


def make_scanner(env: Env) -> LibraryScanner:
    scanner = LibraryScanner(env.ctx)
    env.ctx.scanner = scanner
    return scanner


def tasks(env: Env) -> dict[str, dict]:
    with db.session(str(env.ctx.db_path)) as conn:
        rows = conn.execute("SELECT * FROM tasks").fetchall()
    return {os.path.basename(r["video_path"]): dict(r) for r in rows}


def media(env: Env) -> dict[str, dict]:
    with db.session(str(env.ctx.db_path)) as conn:
        rows = conn.execute("SELECT * FROM media").fetchall()
    return {os.path.basename(r["path"]): dict(r) for r in rows}


class TestScanner:
    def test_initial_scan_detects_and_enqueues(self, env: Env):
        scanner = make_scanner(env)
        movies = env.media / "movies"
        write_video(movies / "a.mkv")
        write_video(movies / "b.mkv")
        (movies / "b.zh.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\n你好\n", encoding="utf-8")
        write_video(movies / "c.mp4")
        (movies / "c.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nHello there\n", encoding="utf-8")
        (movies / "notes.txt").write_text("ignore me", encoding="utf-8")
        write_video(movies / ".hidden.mkv")
        write_video(movies / "@eaDir" / "thumb.mkv")
        write_video(movies / "sub" / "d.avi")

        result = scanner.scan("test")
        assert result["ok"] and not result["busy"]
        assert result["videos_found"] == 4
        assert result["new"] == 4
        assert result["has_subtitle"] == 1
        assert result["queued"] == 3
        assert result["changed"] == 0 and result["removed"] == 0

        m = media(env)
        assert m["b.mkv"]["status"] == "has_zh" and m["b.mkv"]["subtitle_kind"] == "tagged"
        assert m["a.mkv"]["status"] == "tracked"
        assert m["c.mp4"]["status"] == "tracked"
        assert m["d.avi"]["status"] == "tracked"
        t = tasks(env)
        assert set(t) == {"a.mkv", "c.mp4", "d.avi"}
        assert all(row["status"] == "queued" for row in t.values())
        assert t["a.mkv"]["root"] == str(env.media)

        # 第二次扫描：增量，不重复入队
        result2 = scanner.scan("test")
        assert result2["new"] == 0 and result2["queued"] == 0 and result2["changed"] == 0
        assert result2["videos_found"] == 4 and result2["has_subtitle"] == 1
        assert len(tasks(env)) == 3

    def test_incremental_add_and_change(self, env: Env):
        scanner = make_scanner(env)
        movies = env.media / "movies"
        write_video(movies / "a.mkv")
        scanner.scan()
        # 任务先置为失败，模拟处理失败后源文件被替换
        with db.session(str(env.ctx.db_path)) as conn:
            conn.execute("UPDATE tasks SET status='failed', error='boom', attempts=3 WHERE video_path=?", (str(movies / "a.mkv"),))
            conn.execute("UPDATE media SET status='missing' WHERE path=?", (str(movies / "a.mkv"),))

        time.sleep(0.01)
        write_video(movies / "a.mkv", b"new-content-" * 128)
        write_video(movies / "e.mkv")
        result = scanner.scan()
        assert result["new"] == 1 and result["queued"] == 2 and result["changed"] == 1
        t = tasks(env)
        assert t["e.mkv"]["status"] == "queued"
        assert t["a.mkv"]["status"] == "queued" and t["a.mkv"]["error"] == "" and t["a.mkv"]["attempts"] == 0
        assert media(env)["a.mkv"]["status"] == "tracked"

    def test_embedded_chinese_subtitle_skips(self, env: Env):
        scanner = make_scanner(env)
        movies = env.media / "movies"
        write_video(movies / "emb.mkv")
        env.fake.embedded_zh_names.add("emb.mkv")
        result = scanner.scan()
        assert result["has_subtitle"] == 1 and result["queued"] == 0
        m = media(env)["emb.mkv"]
        assert m["status"] == "has_zh" and m["subtitle_kind"] == "embedded"
        assert m["subtitle_path"] == "" and m["embedded_probe"] != ""
        assert "emb.mkv" not in tasks(env)
        # 手动入队同样拒绝
        info = scanner.inspect_video(str(movies / "emb.mkv"))
        assert info["ok"] is False and info["code"] == "subtitle_exists"
        assert info["subtitle_kind"] == "embedded" and "内嵌" in info["error"]
        # 再次扫描不重复探测，仍保持 has_zh
        calls = []
        original = env.fake.embedded_zh_names
        from app import audio as audio_mod
        orig_fn = audio_mod.has_embedded_chinese_subtitle
        audio_mod.has_embedded_chinese_subtitle = lambda p: calls.append(p) or (os.path.basename(p) in original)
        try:
            result2 = scanner.scan()
        finally:
            audio_mod.has_embedded_chinese_subtitle = orig_fn
        assert result2["queued"] == 0 and media(env)["emb.mkv"]["status"] == "has_zh"
        assert calls == []

    def test_scan_running_task_is_canceled_when_chinese_subtitle_appears(self, env: Env, client):
        def blocker(audio_path, on_progress, abort_check):
            deadline = time.time() + 10
            while time.time() < deadline:
                abort_check()
                time.sleep(0.05)

        env.fake.transcribe_hook = blocker
        movies = env.media / "movies"
        write_video(movies / "run.mkv")
        resp = client.post("/api/scan", json={})
        assert resp.status_code == 200
        task = tasks(env)["run.mkv"]
        deadline = time.time() + 6
        while time.time() < deadline:
            if tasks(env)["run.mkv"]["status"] == "running":
                break
            time.sleep(0.05)
        assert tasks(env)["run.mkv"]["status"] == "running"
        (movies / "run.chs.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\n中文字幕\n", encoding="utf-8")
        resp = client.post("/api/scan", json={})
        assert resp.status_code == 200
        deadline = time.time() + 8
        row = tasks(env)["run.mkv"]
        while time.time() < deadline and row["status"] not in ("canceled",):
            time.sleep(0.05)
            row = tasks(env)["run.mkv"]
        assert row["status"] == "canceled"
        m = media(env)["run.mkv"]
        assert m["status"] == "has_zh" and m["subtitle_kind"] == "tagged"
        assert not (movies / "run.zh.srt").exists()

    def test_external_chinese_subtitle_cancels_queued_task(self, env: Env):
        scanner = make_scanner(env)
        movies = env.media / "movies"
        write_video(movies / "a.mkv")
        scanner.scan()
        (movies / "a.chs.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\n中文字幕\n", encoding="utf-8")
        result = scanner.scan()
        assert result["has_subtitle"] == 1 and result["queued"] == 0
        t = tasks(env)["a.mkv"]
        assert t["status"] == "canceled" and "已存在中文字幕" in t["message"]
        assert media(env)["a.mkv"]["status"] == "has_zh"

    def test_deleted_generated_subtitle_requeues(self, env: Env):
        scanner = make_scanner(env)
        movies = env.media / "movies"
        video = write_video(movies / "a.mkv")
        scanner.scan()
        srt = movies / "a.zh.srt"
        srt.write_text("1\n00:00:01,000 --> 00:00:02,000\n你好\n", encoding="utf-8")
        with db.session(str(env.ctx.db_path)) as conn:
            conn.execute("UPDATE tasks SET status='done', progress=1, output_path=? WHERE video_path=?", (str(srt), str(video)))
            conn.execute("UPDATE media SET status='has_zh', subtitle_path=?, subtitle_kind='generated' WHERE path=?", (str(srt), str(video)))
        # 字幕还在：不重新入队
        r1 = scanner.scan()
        assert r1["queued"] == 0 and tasks(env)["a.mkv"]["status"] == "done"
        # 删除字幕：重新入队并重置任务
        srt.unlink()
        r2 = scanner.scan()
        assert r2["queued"] == 1 and r2["has_subtitle"] == 0
        t = tasks(env)["a.mkv"]
        assert t["status"] == "queued" and t["progress"] == 0 and media(env)["a.mkv"]["status"] == "tracked"

    def test_removed_video_cleanup(self, env: Env):
        scanner = make_scanner(env)
        movies = env.media / "movies"
        a = write_video(movies / "a.mkv")
        write_video(movies / "b.mkv")
        scanner.scan()
        a.unlink()
        time.sleep(0.01)
        result = scanner.scan()
        assert result["removed"] == 1
        m = media(env)
        assert "a.mkv" not in m and "b.mkv" in m
        assert tasks(env)["a.mkv"]["status"] == "canceled"
        assert "源文件已不存在" in tasks(env)["a.mkv"]["message"]

    def test_ignored_media_not_requeued_until_changed(self, env: Env):
        scanner = make_scanner(env)
        movies = env.media / "movies"
        video = write_video(movies / "a.mkv")
        scanner.scan()
        media_id = media(env)["a.mkv"]["id"]
        assert scanner.ignore_media(media_id)["ok"]
        assert tasks(env)["a.mkv"]["status"] == "canceled"
        assert media(env)["a.mkv"]["status"] == "ignored"
        r = scanner.scan()
        assert r["queued"] == 0 and r["ignored"] == 1
        assert tasks(env)["a.mkv"]["status"] == "canceled"
        # 文件变化后重新评估并入队
        time.sleep(0.01)
        write_video(video, b"changed" * 200)
        r2 = scanner.scan()
        assert r2["changed"] == 1 and r2["queued"] == 1 and r2["ignored"] == 0
        assert tasks(env)["a.mkv"]["status"] == "queued"

    def test_auto_generate_off_only_records(self, env: Env):
        scanner = make_scanner(env)
        env.ctx.settings.save({"auto_generate": False})
        write_video(env.media / "movies" / "a.mkv")
        result = scanner.scan()
        assert result["queued"] == 0 and result["new"] == 1
        assert media(env)["a.mkv"]["status"] == "missing"
        assert tasks(env) == {}

    def test_min_size_filter(self, env: Env):
        scanner = make_scanner(env)
        env.ctx.settings.save({"min_file_size_mb": 1})
        movies = env.media / "movies"
        (movies / "tiny.mkv").write_bytes(b"x" * 100)
        write_video(movies / "big.mkv", b"x" * (1024 * 1024 + 10))
        result = scanner.scan()
        assert result["videos_found"] == 1
        assert "big.mkv" in media(env) and "tiny.mkv" not in media(env)

    def test_partial_scan_and_outside_root(self, env: Env):
        scanner = make_scanner(env)
        write_video(env.media / "movies" / "a.mkv")
        write_video(env.media / "other" / "b.mkv")
        scanner.scan()
        (env.media / "movies" / "a.mkv").unlink()
        write_video(env.media / "movies" / "c.mkv")
        res = scanner.scan(root=str(env.media))
        assert res["queued"] == 1 and res["removed"] == 0
        assert "b.mkv" in media(env) and "a.mkv" in media(env) and "c.mkv" in media(env)
        outside = scanner.scan(root=str(env.data_dir))
        assert outside["ok"] is False and "不在媒体库配置中" in outside["errors"][0]

    def test_scan_missing_root_records_error(self, env: Env):
        scanner = make_scanner(env)
        env.ctx.settings.save({"media_roots": [str(env.media / "nope")]})
        res = scanner.scan()
        assert res["ok"] is True and res["status"] == "done_with_errors" and res["roots"] == 0
        assert any("目录不存在" in e for e in res["errors"])

    def test_add_video_validation(self, env: Env):
        scanner = make_scanner(env)
        movies = env.media / "movies"
        video = write_video(movies / "a.mkv")
        ok = scanner.add_video(str(video), priority=5)
        assert ok["ok"] and ok["created"] and ok["task"]["priority"] == 5
        # 已入队再点：不重复创建
        again = scanner.add_video(str(video))
        assert again["ok"] and again["created"] is False
        # 有中文字幕的视频拒绝
        b = write_video(movies / "b.mkv")
        (movies / "b.zh.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\n你好\n", encoding="utf-8")
        rejected = scanner.add_video(str(b))
        assert rejected["ok"] is False and rejected["code"] == "subtitle_exists"
        # 配置目录之外拒绝
        outside = env.data_dir / "x.mkv"
        write_video(outside)
        res = scanner.add_video(str(outside))
        assert res["ok"] is False and res["code"] == "outside_roots"
        # 不存在的文件
        missing = scanner.add_video(str(movies / "missing.mkv"))
        assert missing["ok"] is False and missing["code"] == "not_found"

    def test_scan_summary_persisted(self, env: Env):
        scanner = make_scanner(env)
        write_video(env.media / "movies" / "a.mkv")
        res = scanner.scan("manual")
        with db.session(str(env.ctx.db_path)) as conn:
            row = conn.execute("SELECT * FROM scan_runs WHERE id=?", (res["run_id"],)).fetchone()
            events = conn.execute("SELECT * FROM events ORDER BY id DESC").fetchall()
        assert row["status"] == "done" and row["videos_found"] == 1 and row["queued"] == 1
        assert row["finished_at"] >= row["started_at"]
        assert any("扫描完成" in e["message"] for e in events)
