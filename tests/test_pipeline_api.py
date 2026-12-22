"""端到端流水线 / 队列 / 断点续传 / API 测试（使用假引擎与真实 SQLite、文件系统）。"""

from __future__ import annotations

import json
import os
import time

from app import audio, db
from app.engines.base import TranslationFormatError as TranslationFormatErrorSafe
from app.engines.base import TranslatorError as TranslatorErrorSafe
from tests.conftest import Env, find_task, wait_task, write_video, write_wav


def add_video(env: Env, name: str = "movie.mkv", **kwargs):
    return write_video(env.media / "movies" / name, **kwargs)


def scan(client):
    resp = client.post("/api/scan", json={})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["ok"], data
    return data


class TestPipelineEndToEnd:
    def test_full_pipeline_generates_translated_srt(self, env: Env, client):
        video = add_video(env)
        result = scan(client)
        assert result["queued"] == 1
        task = find_task(client, "movie.mkv")
        done = wait_task(client, task["id"], ("done",))

        assert done["progress"] == 1.0 and done["stage"] == "done"
        assert done["chunk_total"] == 3 and done["chunks_done"] == 3
        assert done["segment_total"] == 6 and done["segments_translated"] == 6
        assert done["source_language"] == "en"
        assert done["engine"] == "faster-whisper:small:int8+ollama:qwen2.5:1.5b-instruct"
        assert done["attempts"] == 1 and done["error"] == ""
        assert done["duration_seconds"] == 150.0
        assert env.fake.transcribe_calls == ["chunk_0000.wav", "chunk_0001.wav", "chunk_0002.wav"]
        assert env.fake.translate_calls == [
            ["line 0-0", "line 0-1"], ["line 1-0", "line 1-1"], ["line 2-0", "line 2-1"],
        ]

        srt_path = env.media / "movies" / "movie.zh.srt"
        assert srt_path.is_file()
        content = srt_path.read_text(encoding="utf-8")
        assert done["output_path"] == str(srt_path)
        assert content == (
            "1\n00:00:00,500 --> 00:00:02,000\n[简体中文] line 0-0\n\n"
            "2\n00:00:10,500 --> 00:00:12,000\n[简体中文] line 0-1\n\n"
            "3\n00:01:00,500 --> 00:01:02,000\n[简体中文] line 1-0\n\n"
            "4\n00:01:10,500 --> 00:01:12,000\n[简体中文] line 1-1\n\n"
            "5\n00:02:00,500 --> 00:02:02,000\n[简体中文] line 2-0\n\n"
            "6\n00:02:10,500 --> 00:02:12,000\n[简体中文] line 2-1\n"
        )
        # 工作目录清理
        assert not (env.ctx.work_dir / f"task-{task['id']}").exists()

        # 媒体状态与预览接口
        with db.session(str(env.ctx.db_path)) as conn:
            m = conn.execute("SELECT * FROM media WHERE path=?", (str(video),)).fetchone()
        assert m["status"] == "has_zh" and m["subtitle_kind"] == "generated" and m["subtitle_path"] == str(srt_path)

        preview = client.get(f"/api/tasks/{task['id']}/subtitle")
        assert preview.status_code == 200 and preview.json()["content"] == content

        dash = client.get("/api/dashboard").json()
        assert dash["library"]["total"] == 1 and dash["library"]["has_zh"] == 1
        assert dash["library"]["coverage"] == 1.0
        assert dash["queue"]["done"] == 1 and dash["queue"]["done_24h"] == 1
        assert any("字幕已生成" in e["message"] for e in dash["events"])
        assert dash["recent"][0]["id"] == task["id"]

        # 再次扫描：已有生成的中文字幕，不重复入队
        result2 = scan(client)
        assert result2["queued"] == 0 and result2["has_subtitle"] == 1
        assert client.get("/api/tasks").json()["counts"]["all"] == 1

    def test_resume_after_translator_failure_uses_checkpoints(self, env: Env, client):
        state = env.fake
        video = add_video(env)

        def hook(texts):
            # 第一次尝试：第二批翻译时服务不可用
            if len(state.translate_calls) == 2 and hook.fail:
                raise TranslatorErrorSafe("模拟翻译服务超时")
        hook.fail = True
        state.translator_hook = hook

        scan(client)
        task = find_task(client, "movie.mkv")
        requeued = wait_task(client, task["id"], ("queued",), timeout=8)
        assert "模拟翻译服务超时" in requeued["error"]
        assert requeued["attempts"] == 1 and "自动重试" in requeued["message"]
        assert requeued["next_run_at"] > time.time()
        assert requeued["segments_translated"] == 2 and requeued["segment_total"] == 6
        # 转写只做了一遍，3 批里完成 1 批
        assert state.transcribe_calls == ["chunk_0000.wav", "chunk_0001.wav", "chunk_0002.wav"]
        assert len(state.translate_calls) == 2
        work = env.ctx.work_dir / f"task-{task['id']}"
        checkpoint = json.loads((work / "translate" / "batch_0000.json").read_text(encoding="utf-8"))
        assert checkpoint["items"] == {"0": "[简体中文] line 0-0", "1": "[简体中文] line 0-1"}
        assert (work / "chunks" / "transcript_0002.json").exists()
        assert not (env.media / "movies" / "movie.zh.srt").exists()

        # 服务恢复，手动把下次执行时间提前并唤醒队列
        hook.fail = False
        with db.session(str(env.ctx.db_path)) as conn:
            conn.execute("UPDATE tasks SET next_run_at = 0 WHERE id = ?", (task["id"],))
        env.ctx.notify_queue()
        done = wait_task(client, task["id"], ("done",), timeout=10)

        assert done["attempts"] == 2 and done["segments_translated"] == 6
        # 没有重新转写；翻译只补做了剩余两批（第一批命中检查点/缓存）
        assert state.transcribe_calls == ["chunk_0000.wav", "chunk_0001.wav", "chunk_0002.wav"]
        assert state.translate_calls[2:] == [
            ["line 1-0", "line 1-1"], ["line 2-0", "line 2-1"],
        ]
        content = (env.media / "movies" / "movie.zh.srt").read_text(encoding="utf-8")
        assert content.count("[简体中文] line") == 6
        with db.session(str(env.ctx.db_path)) as conn:
            cache_rows = conn.execute("SELECT COUNT(*) AS c FROM translation_cache").fetchone()["c"]
        assert cache_rows == 6

    def test_resume_after_service_restart_from_checkpoint(self, env: Env):
        """模拟进程崩溃后重启：running 任务退回队列，已完成的音频分块直接复用。"""
        from fastapi.testclient import TestClient
        from app.main import create_app

        state = env.fake
        state.segments_per_chunk = 1
        video = add_video(env, "crashed.mkv")
        state.durations["crashed.mkv"] = 130.0
        now = time.time()
        with db.session(str(env.ctx.db_path)) as conn:
            conn.execute(
                "INSERT INTO media (path, root, rel_path, dir, stem, ext, size, mtime_ns, fingerprint, status, "
                "first_seen, last_seen) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'tracked', ?, ?)",
                (str(video), str(env.media), "movies/crashed.mkv", str(video.parent), "crashed", ".mkv",
                 video.stat().st_size, video.stat().st_mtime_ns, "1:1", now, now),
            )
            cur = conn.execute(
                "INSERT INTO tasks (media_id, video_path, root, size, mtime_ns, fingerprint, status, stage, "
                "attempts, progress, message, created_at, updated_at, started_at, work_dir) "
                "VALUES (1, ?, ?, ?, ?, '1:1', 'running', 'transcribe', 1, 0.3, '语音识别中', ?, ?, ?, '')",
                (str(video), str(env.media), video.stat().st_size, video.stat().st_mtime_ns, now, now, now),
            )
            task_id = cur.lastrowid
        # 构造崩溃前留下的检查点：完整音频、分块元数据、第 0 块识别结果
        work = env.ctx.work_dir / f"task-{task_id}"
        wav = work / "audio.wav"
        write_wav(wav, 130.0)
        chunks_dir = work / "chunks"
        files = audio.split_wav(str(wav), str(chunks_dir), 60)
        (chunks_dir / "meta.json").write_text(json.dumps({"chunk_seconds": 60, "count": 3}), encoding="utf-8")
        (chunks_dir / "transcript_0000.json").write_text(json.dumps({
            "chunk": 0, "offset": 0, "language": "ja", "language_probability": 0.9,
            "segments": [{"start": 1.0, "end": 2.0, "text": "cached line"}],
        }, ensure_ascii=False), encoding="utf-8")
        assert len(files) == 3

        app = create_app(env.ctx)
        with TestClient(app) as client:
            done = wait_task(client, task_id, ("done",), timeout=10)
            assert done["chunk_total"] == 3 and done["chunks_done"] == 3
            assert done["segment_total"] == 3 and done["segments_translated"] == 3
            assert done["source_language"] == "ja"
            # 没有重新抽音频、没有重跑第 0 块
            assert state.extract_calls == []
            assert state.transcribe_calls == ["chunk_0001.wav", "chunk_0002.wav"]
            assert state.translate_calls == [["cached line", "line 1-0"], ["line 2-0"]]
            content = (env.media / "movies" / "crashed.zh.srt").read_text(encoding="utf-8")
            assert "cached line" in content and "line 1-0" in content and "line 2-0" in content
            events = client.get("/api/dashboard").json()["events"]
            assert any("恢复 1 个未完成任务" in e["message"] for e in events)

    def test_cancel_running_then_retry(self, env: Env, client):
        state = env.fake

        def blocker(audio_path, on_progress, abort_check):
            deadline = time.time() + 10
            while time.time() < deadline:
                abort_check()  # 用户取消后抛出 TaskCancelled
                time.sleep(0.05)

        state.transcribe_hook = blocker
        add_video(env, "cancel.mkv")
        scan(client)
        task = find_task(client, "cancel.mkv")
        wait_task(client, task["id"], ("running",), timeout=5)
        time.sleep(0.1)
        resp = client.post(f"/api/tasks/{task['id']}/cancel")
        assert resp.status_code == 200 and resp.json()["result"]["status"] == "cancelling"
        canceled = wait_task(client, task["id"], ("canceled",), timeout=6)
        assert canceled["message"] == "已取消" and canceled["error"] == ""
        assert not (env.media / "movies" / "cancel.zh.srt").exists()
        work = env.ctx.work_dir / f"task-{task['id']}"
        assert (work / "chunks" / "chunk_0000.wav").exists()
        # 取消已结束的任务 → 409
        assert client.post(f"/api/tasks/{task['id']}/cancel").status_code == 409

        state.transcribe_hook = None
        state.transcribe_calls.clear()
        retry = client.post(f"/api/tasks/{task['id']}/retry")
        assert retry.status_code == 200 and retry.json()["status"] == "queued"
        done = wait_task(client, task["id"], ("done",), timeout=10)
        assert done["attempts"] == 1
        # 音频复用：重试未重新抽取
        assert state.extract_calls == ["cancel.mkv"]
        assert (env.media / "movies" / "cancel.zh.srt").exists()

    def test_cancel_queued_task(self, env: Env, client):
        client.post("/api/queue/pause")
        add_video(env, "paused.mkv")
        scan(client)
        task = find_task(client, "paused.mkv")
        time.sleep(0.6)
        assert client.get(f"/api/tasks/{task['id']}").json()["status"] == "queued"
        resp = client.post(f"/api/tasks/{task['id']}/cancel")
        assert resp.status_code == 200
        body = resp.json()
        assert body["result"]["status"] == "canceled" and body["task"]["message"] == "已取消"
        assert env.fake.transcribe_calls == []
        media = client.get("/api/media", params={"status": "missing"}).json()["items"]
        assert any(m["name"] == "paused.mkv" for m in media)

    def test_queue_pause_blocks_until_resume(self, env: Env, client):
        assert client.post("/api/queue/pause").json()["paused"] is True
        add_video(env, "late.mkv")
        scan(client)
        task = find_task(client, "late.mkv")
        time.sleep(0.6)
        assert client.get(f"/api/tasks/{task['id']}").json()["status"] == "queued"
        dash = client.get("/api/dashboard").json()
        assert dash["queue"]["paused"] is True and dash["queue"]["queued"] == 1
        assert client.post("/api/queue/resume").json()["paused"] is False
        done = wait_task(client, task["id"], ("done",), timeout=10)
        assert done["progress"] == 1.0

    def test_permanent_no_audio_fails_without_retry(self, env: Env, client):
        env.fake.no_audio_names.add("silent.mkv")
        add_video(env, "silent.mkv")
        scan(client)
        task = find_task(client, "silent.mkv")
        failed = wait_task(client, task["id"], ("failed",), timeout=8)
        assert "音频轨道" in failed["error"] and failed["attempts"] == 1
        assert failed["finished_at"] is not None
        assert env.fake.transcribe_calls == []
        media = client.get("/api/media", params={"status": "missing"}).json()["items"]
        assert any(m["name"] == "silent.mkv" and m["task_status"] == "failed" for m in media)
        # 失败后自动扫描不会反复重排
        scan(client)
        time.sleep(0.5)
        assert client.get(f"/api/tasks/{task['id']}").json()["status"] == "failed"

    def test_corrupt_video_fails_permanently(self, env: Env, client):
        env.fake.corrupt_names.add("broken.mkv")
        add_video(env, "broken.mkv")
        scan(client)
        task = find_task(client, "broken.mkv")
        failed = wait_task(client, task["id"], ("failed",), timeout=8)
        assert "无法解析媒体" in failed["error"] and failed["attempts"] == 1

    def test_retries_exhausted_marks_failed(self, env: Env, client):
        env.ctx.settings.save({"task_max_attempts": 2})
        state = env.fake

        def always_fail(texts):
            raise TranslatorErrorSafe("翻译服务持续不可用")

        state.translator_hook = always_fail
        add_video(env, "fail.mkv")
        scan(client)
        task = find_task(client, "fail.mkv")
        requeued = wait_task(client, task["id"], ("queued",), timeout=8)
        assert requeued["attempts"] == 1 and requeued["next_run_at"] > time.time()
        with db.session(str(env.ctx.db_path)) as conn:
            conn.execute("UPDATE tasks SET next_run_at = 0 WHERE id = ?", (task["id"],))
        env.ctx.notify_queue()
        failed = wait_task(client, task["id"], ("failed",), timeout=8)
        assert failed["attempts"] == 2 and "翻译服务持续不可用" in failed["error"]
        # 转写结果被复用，转写只跑了一遍
        assert state.transcribe_calls == ["chunk_0000.wav", "chunk_0001.wav", "chunk_0002.wav"]
        # 手动重试会把 attempts 归零并重新排队
        retry = client.post(f"/api/tasks/{task['id']}/retry")
        assert retry.status_code == 200 and retry.json()["attempts"] == 0

    def test_translator_disabled_outputs_source_text(self, env: Env, client):
        env.ctx.settings.save({"translator_backend": "none"})
        add_video(env, "raw.mkv")
        scan(client)
        task = find_task(client, "raw.mkv")
        done = wait_task(client, task["id"], ("done",), timeout=10)
        assert done["engine"] == "faster-whisper:small:int8"
        assert env.fake.translate_calls == []
        content = (env.media / "movies" / "raw.zh.srt").read_text(encoding="utf-8")
        assert "[简体中文]" not in content and "line 0-0" in content and content.count("-->") == 6

    def test_bilingual_output(self, env: Env, client):
        env.ctx.settings.save({"bilingual": True})
        add_video(env, "bi.mkv")
        scan(client)
        task = find_task(client, "bi.mkv")
        wait_task(client, task["id"], ("done",), timeout=10)
        content = (env.media / "movies" / "bi.zh.srt").read_text(encoding="utf-8")
        assert "line 0-0\n[简体中文] line 0-0\n" in content

    def test_output_suffix_avoids_overwriting_english_srt(self, env: Env, client):
        env.ctx.settings.save({"output_suffix": ".srt"})
        movies = env.media / "movies"
        add_video(env, "conflict.mkv")
        (movies / "conflict.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nExisting English subtitle\n", encoding="utf-8")
        scan(client)
        task = find_task(client, "conflict.mkv")
        done = wait_task(client, task["id"], ("done",), timeout=10)
        assert done["output_path"].endswith("conflict.zh.srt")
        assert "Existing English subtitle" in (movies / "conflict.srt").read_text(encoding="utf-8")
        assert (movies / "conflict.zh.srt").is_file()

    def test_translation_format_error_splits_batch(self, env: Env, client):
        state = env.fake

        def flaky(texts):
            # 一批 2 行时输出错乱，单行时才正常
            if len(texts) > 1 and len(state.translate_calls) == 1:
                raise TranslationFormatErrorSafe("行数不匹配")

        state.translator_hook = flaky
        add_video(env, "split.mkv")
        scan(client)
        task = find_task(client, "split.mkv")
        done = wait_task(client, task["id"], ("done",), timeout=10)
        assert done["status"] == "done"
        # 第 1 批拆成两个单行请求，随后两批正常 → 共 5 次调用
        assert state.translate_calls == [
            ["line 0-0", "line 0-1"], ["line 0-0"], ["line 0-1"],
            ["line 1-0", "line 1-1"], ["line 2-0", "line 2-1"],
        ]

    def test_short_single_chunk_video(self, env: Env, client):
        env.fake.durations["short.mkv"] = 42.0
        env.fake.segments_per_chunk = 1
        add_video(env, "short.mkv")
        scan(client)
        task = find_task(client, "short.mkv")
        done = wait_task(client, task["id"], ("done",), timeout=10)
        assert done["chunk_total"] == 1 and done["segment_total"] == 1
        content = (env.media / "movies" / "short.zh.srt").read_text(encoding="utf-8")
        assert content == "1\n00:00:00,500 --> 00:00:02,000\n[简体中文] line 0-0\n"

    def test_empty_transcript_fails_permanently(self, env: Env, client):
        env.fake.segments_per_chunk = 0
        add_video(env, "mute.mkv")
        scan(client)
        task = find_task(client, "mute.mkv")
        failed = wait_task(client, task["id"], ("failed",), timeout=8)
        assert "未识别到可用语音" in failed["error"] and failed["attempts"] == 1


class TestApiAndQueue:
    def test_priority_order(self, env: Env, client):
        client.post("/api/queue/pause")
        add_video(env, "first.mkv")
        add_video(env, "second.mkv")
        scan(client)
        first = find_task(client, "first.mkv")
        second = find_task(client, "second.mkv")
        r = client.post(f"/api/tasks/{second['id']}/priority", json={"priority": 10})
        assert r.status_code == 200 and r.json()["priority"] == 10
        client.post("/api/queue/resume")
        a = wait_task(client, first["id"], ("done",), timeout=10)
        b = wait_task(client, second["id"], ("done",), timeout=10)
        assert b["started_at"] <= a["started_at"]
        assert env.fake.transcribe_calls[:3] == ["chunk_0000.wav", "chunk_0001.wav", "chunk_0002.wav"]

    def test_task_list_filters_search_and_pagination(self, env: Env, client):
        client.post("/api/queue/pause")
        env.ctx.settings.save({"task_max_attempts": 1})
        env.fake.no_audio_names.add("bad-one.mkv")
        add_video(env, "alpha.mkv")
        add_video(env, "beta.mkv")
        add_video(env, "bad-one.mkv")
        scan(client)
        # bad-one 是永久错误，即使队列暂停也需恢复一次来处理
        client.post("/api/queue/resume")
        bad = find_task(client, "bad-one.mkv")
        wait_task(client, bad["id"], ("failed",), timeout=8)
        deadline = time.time() + 10
        while time.time() < deadline:
            counts = client.get("/api/tasks").json()["counts"]
            if counts["done"] == 2:
                break
            time.sleep(0.05)
        counts = client.get("/api/tasks").json()["counts"]
        assert counts == {"all": 3, "queued": 0, "running": 0, "done": 2, "failed": 1, "canceled": 0}
        done_list = client.get("/api/tasks", params={"status": "done"}).json()
        assert done_list["total"] == 2 and all(t["status"] == "done" for t in done_list["items"])
        failed_list = client.get("/api/tasks", params={"status": "failed"}).json()
        assert failed_list["total"] == 1 and failed_list["items"][0]["video_name"] == "bad-one.mkv"
        search = client.get("/api/tasks", params={"q": "alp"}).json()
        assert search["total"] == 1 and search["items"][0]["video_name"] == "alpha.mkv"
        page = client.get("/api/tasks", params={"limit": 1, "offset": 1}).json()
        assert page["total"] == 3 and len(page["items"]) == 1
        # LIKE 通配符被转义
        assert client.get("/api/tasks", params={"q": "%"}).json()["total"] == 0

    def test_retry_and_delete_and_clear(self, env: Env, client):
        env.fake.no_audio_names.add("bad.mkv")
        add_video(env, "bad.mkv")
        scan(client)
        task = find_task(client, "bad.mkv")
        wait_task(client, task["id"], ("failed",), timeout=8)
        assert client.post(f"/api/tasks/{task['id']}/retry").status_code == 200
        wait_task(client, task["id"], ("failed",), timeout=8)
        # 删除失败记录 → 媒体标记为已忽略
        assert client.delete(f"/api/tasks/{task['id']}").status_code == 200
        assert client.get(f"/api/tasks/{task['id']}").status_code == 404
        media = client.get("/api/media", params={"status": "ignored"}).json()
        assert media["total"] == 1 and media["items"][0]["name"] == "bad.mkv"

        # 清理已完成记录
        env.fake.no_audio_names.clear()
        add_video(env, "good.mkv")
        scan(client)
        good = find_task(client, "good.mkv")
        wait_task(client, good["id"], ("done",), timeout=10)
        cleared = client.post("/api/tasks/clear", json={"status": "done"})
        assert cleared.status_code == 200 and cleared.json()["removed"] == 1
        # 已完成且有字幕的媒体保持 has_zh
        has = client.get("/api/media", params={"status": "has_zh"}).json()
        assert has["total"] == 1 and has["items"][0]["name"] == "good.mkv"

    def test_retry_done_rejected_and_missing_file_rejected(self, env: Env, client):
        add_video(env, "ok.mkv")
        scan(client)
        task = find_task(client, "ok.mkv")
        wait_task(client, task["id"], ("done",), timeout=10)
        assert client.post(f"/api/tasks/{task['id']}/retry").status_code == 409
        # 已完成任务的记录删除后，媒体变为忽略（已有字幕不改变）
        env.fake.no_audio_names.add("gone.mkv")
        add_video(env, "gone.mkv")
        scan(client)
        t2 = find_task(client, "gone.mkv")
        wait_task(client, t2["id"], ("failed",), timeout=8)
        (env.media / "movies" / "gone.mkv").unlink()
        r = client.post(f"/api/tasks/{t2['id']}/retry")
        assert r.status_code == 409 and "源文件不存在" in r.json()["detail"]

    def test_batch_retry_failed_endpoint(self, env: Env, client):
        for name in ("bad1.mkv", "bad2.mkv", "bad3.mkv"):
            env.fake.no_audio_names.add(name)
            add_video(env, name)
        add_video(env, "good.mkv")
        scan(client)
        for name in ("bad1.mkv", "bad2.mkv", "bad3.mkv"):
            wait_task(client, find_task(client, name)["id"], ("failed",), timeout=8)
        wait_task(client, find_task(client, "good.mkv")["id"], ("done",), timeout=10)
        (env.media / "movies" / "bad3.mkv").unlink()

        assert client.post("/api/queue/pause").status_code == 200
        resp = client.post("/api/tasks/retry-failed")
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["queued"] == 2 and body["skipped"] == 1
        assert body["skipped_items"][0]["video_name"] == "bad3.mkv"
        assert "源文件不存在" in body["skipped_items"][0]["reason"]
        queued = client.get("/api/tasks", params={"status": "queued"}).json()
        assert queued["total"] == 2
        assert all(t["attempts"] == 0 and t["stage"] == "probe" and t["message"] == "等待重试" for t in queued["items"])
        counts = client.get("/api/tasks").json()["counts"]
        assert counts["queued"] == 2 and counts["failed"] == 1 and counts["done"] == 1
        tracked = client.get("/api/media", params={"status": "tracked"}).json()
        assert tracked["total"] == 2
        again = client.post("/api/tasks/retry-failed").json()
        assert again["queued"] == 0 and again["skipped"] == 1

    def test_media_enqueue_ignore_and_subtitle_endpoints(self, env: Env, client):
        client.post("/api/queue/pause")
        add_video(env, "m.mkv")
        scan(client)
        missing = client.get("/api/media", params={"status": "missing"}).json()
        assert missing["total"] == 0  # 已入队（tracked）
        tracked = client.get("/api/media", params={"status": "tracked"}).json()
        assert tracked["total"] == 1
        media_id = tracked["items"][0]["id"]
        # 已在队列中，再次入队被拒绝
        assert client.post(f"/api/media/{media_id}/enqueue").status_code == 409
        # 忽略排队中的媒体 → 任务取消、状态 ignored
        assert client.post(f"/api/media/{media_id}/ignore").status_code == 200
        ignored = client.get("/api/media", params={"status": "ignored"}).json()
        assert ignored["total"] == 1
        task = find_task(client, "m.mkv")
        assert task["status"] == "canceled" and "已忽略" in task["message"]
        # 从已忽略重新入队
        enq = client.post(f"/api/media/{media_id}/enqueue")
        assert enq.status_code == 200 and enq.json()["created"] is True
        assert enq.json()["task"]["priority"] == 0
        # 不存在的媒体
        assert client.post("/api/media/99999/enqueue").status_code == 404
        assert client.post("/api/media/99999/ignore").status_code == 404
        # 字幕预览：尚未生成
        assert client.get(f"/api/tasks/{task['id']}/subtitle").status_code == 404
        # 恢复队列并完成，之后对已有中文字幕的媒体入队被拒绝
        client.post("/api/queue/resume")
        done = wait_task(client, task["id"], ("done",), timeout=10)
        assert client.post(f"/api/media/{media_id}/enqueue").status_code == 409
        sub = client.get(f"/api/tasks/{done['id']}/subtitle")
        assert sub.status_code == 200 and "line 0-0" in sub.json()["content"]

    def test_manual_task_create_endpoint(self, env: Env, client):
        video = add_video(env, "manual.mkv")
        resp = client.post("/api/tasks", json={"video_path": str(video), "priority": 3})
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["created"] and body["task"]["priority"] == 3
        wait_task(client, body["task"]["id"], ("done",), timeout=10)
        # 已有中文字幕的视频手动入队 → 409
        again = client.post("/api/tasks", json={"video_path": str(video)})
        assert again.status_code == 409

    def test_dashboard_and_system_endpoints(self, env: Env, client):
        health = client.get("/api/health").json()
        assert health["status"] == "ok" and health["version"]
        system = client.get("/api/system").json()
        assert system["cpu_count"] >= 1 and system["memory"]["total"] > 0
        assert "ffmpeg" in system and "data_dir" in system
        dash = client.get("/api/dashboard").json()
        for key in ("queue", "library", "active", "next", "recent", "events", "last_scan", "engines", "system"):
            assert key in dash
        assert dash["queue"]["limit"] == 1 and dash["queue"]["paused"] is False
        assert dash["engines"]["whisper"]["model"] == "small"

    def test_cancel_and_delete_running_rejected(self, env: Env, client):
        def slow(audio_path, on_progress, abort_check):
            for _ in range(60):
                abort_check()
                time.sleep(0.05)

        env.fake.transcribe_hook = slow
        add_video(env, "busy.mkv")
        scan(client)
        task = find_task(client, "busy.mkv")
        wait_task(client, task["id"], ("running",), timeout=5)
        assert client.delete(f"/api/tasks/{task['id']}").status_code == 409
        assert client.post(f"/api/tasks/{task['id']}/cancel").status_code == 200
        wait_task(client, task["id"], ("canceled",), timeout=8)

    def test_pause_state_persists(self, env: Env, client):
        client.post("/api/queue/pause")
        with db.session(str(env.ctx.db_path)) as conn:
            row = conn.execute("SELECT value FROM kv WHERE key='queue_paused'").fetchone()
        assert row["value"] == "1"
        client.post("/api/queue/resume")
        with db.session(str(env.ctx.db_path)) as conn:
            assert conn.execute("SELECT value FROM kv WHERE key='queue_paused'").fetchone()["value"] == "0"

    def test_pipeline_skips_when_chinese_subtitle_added_before_run(self, env: Env, client):
        client.post("/api/queue/pause")
        video = add_video(env, "late-sub.mkv")
        scan(client)
        task = find_task(client, "late-sub.mkv")
        assert task["status"] == "queued"
        (env.media / "movies" / "late-sub.chs.srt").write_text(
            "1\n00:00:01,000 --> 00:00:02,000\n中文字幕\n", encoding="utf-8",
        )
        client.post("/api/queue/resume")
        skipped = wait_task(client, task["id"], ("canceled",), timeout=8)
        assert skipped["message"] == "已存在中文字幕，已跳过"
        assert env.fake.transcribe_calls == [] and env.fake.translate_calls == []
        assert not (env.media / "movies" / "late-sub.zh.srt").exists()
        with db.session(str(env.ctx.db_path)) as conn:
            m = conn.execute("SELECT * FROM media WHERE path=?", (str(video),)).fetchone()
        assert m["status"] == "has_zh" and m["subtitle_kind"] == "tagged"

    def test_pipeline_skips_when_embedded_chinese_subtitle_found(self, env: Env, client):
        client.post("/api/queue/pause")
        add_video(env, "emb-late.mkv")
        scan(client)
        task = find_task(client, "emb-late.mkv")
        env.fake.embedded_zh_names.add("emb-late.mkv")
        client.post("/api/queue/resume")
        skipped = wait_task(client, task["id"], ("canceled",), timeout=8)
        assert skipped["message"] == "已存在中文字幕，已跳过"
        assert env.fake.transcribe_calls == [] and env.fake.translate_calls == []
        media = client.get("/api/media", params={"status": "has_zh"}).json()["items"]
        assert any(m["name"] == "emb-late.mkv" and m["subtitle_kind"] == "embedded" for m in media)

    def test_chinese_source_audio_skips_translation(self, env: Env, client):
        env.fake.language = "zh"
        add_video(env, "chinese-source.mkv")
        scan(client)
        task = find_task(client, "chinese-source.mkv")
        done = wait_task(client, task["id"], ("done",), timeout=10)
        assert done["source_language"] == "zh"
        assert env.fake.translate_calls == []
        assert not (env.ctx.work_dir / f"task-{task['id']}").exists()
        content = (env.media / "movies" / "chinese-source.zh.srt").read_text(encoding="utf-8")
        assert "line 0-0" in content and "[简体中文]" not in content

    def test_cantonese_source_is_translated_with_dialect_hint(self, env: Env, client):
        env.fake.language = "yue"
        add_video(env, "canto-source.mkv")
        scan(client)
        task = find_task(client, "canto-source.mkv")
        done = wait_task(client, task["id"], ("done",), timeout=10)
        assert done["source_language"] == "yue"
        assert env.fake.translate_calls, "粤语识别的结果必须经过翻译/书面语整理"
        assert env.fake.translate_hints and "粤语" in env.fake.translate_hints[0]
        assert "书面语" in env.fake.translate_hints[0]
        content = (env.media / "movies" / "canto-source.zh.srt").read_text(encoding="utf-8")
        assert "[简体中文] line 0-0" in content

    def test_mixed_cantonese_mandarin_chunks_translate_whole_movie(self, env: Env, client):
        # 三个 60 秒分块：首块普通话、中间块粤语、末块普通话，整体必须走粤语翻译
        env.fake.language = "zh"
        env.fake.chunk_languages = {1: "yue"}
        add_video(env, "mixed-lang.mkv")
        scan(client)
        task = find_task(client, "mixed-lang.mkv")
        done = wait_task(client, task["id"], ("done",), timeout=12)
        assert done["source_language"] == "yue"
        assert done["message"] == "已完成 · 6 条字幕"
        assert env.fake.translate_calls, "混合片只要出现粤语就必须翻译"
        assert all("粤语" in h for h in env.fake.translate_hints)
        content = (env.media / "movies" / "mixed-lang.zh.srt").read_text(encoding="utf-8")
        assert "[简体中文] line 0-0" in content and "[简体中文] line 2-0" in content

    def test_cantonese_target_traditional_still_translates(self, env: Env, client):
        env.ctx.settings.save({"translate_target": "繁体中文"})
        env.fake.language = "yue"
        add_video(env, "canto-trad.mkv")
        scan(client)
        task = find_task(client, "canto-trad.mkv")
        wait_task(client, task["id"], ("done",), timeout=10)
        assert env.fake.translate_calls and "粤语" in env.fake.translate_hints[0]

    def test_pipeline_skips_when_hard_chinese_subtitle_detected(self, env: Env, client):
        env.ctx.settings.save({"hard_subtitle_detect": True})
        client.post("/api/queue/pause")
        video = add_video(env, "hard-sub.mkv")
        scan(client)
        task = find_task(client, "hard-sub.mkv")
        assert task["status"] == "queued"
        env.fake.hard_zh_names.add("hard-sub.mkv")
        client.post("/api/queue/resume")
        skipped = wait_task(client, task["id"], ("canceled",), timeout=8)
        assert skipped["message"] == "已存在中文字幕，已跳过"
        assert env.fake.transcribe_calls == [] and env.fake.translate_calls == []
        assert env.fake.hard_probe_calls == ["hard-sub.mkv"]
        assert not (env.media / "movies" / "hard-sub.zh.srt").exists()
        with db.session(str(env.ctx.db_path)) as conn:
            m = conn.execute("SELECT * FROM media WHERE path=?", (str(video),)).fetchone()
        assert m["status"] == "has_zh" and m["subtitle_kind"] == "hard" and m["subtitle_path"] == ""
        assert m["hard_probe"].endswith("|zh")
        # 重新扫描保持 has_zh，不重复 OCR
        scan(client)
        with db.session(str(env.ctx.db_path)) as conn:
            m = conn.execute("SELECT * FROM media WHERE path=?", (str(video),)).fetchone()
        assert m["status"] == "has_zh" and m["subtitle_kind"] == "hard"
        assert env.fake.hard_probe_calls == ["hard-sub.mkv"]

    def test_pipeline_hard_subtitle_probe_miss_still_generates(self, env: Env, client):
        env.ctx.settings.save({"hard_subtitle_detect": True})
        video = add_video(env, "no-hard-sub.mkv")
        scan(client)
        task = find_task(client, "no-hard-sub.mkv")
        done = wait_task(client, task["id"], ("done",), timeout=10)
        assert done["status"] == "done"
        assert env.fake.hard_probe_calls == ["no-hard-sub.mkv"]
        with db.session(str(env.ctx.db_path)) as conn:
            m = conn.execute("SELECT * FROM media WHERE path=?", (str(video),)).fetchone()
        assert m["status"] == "has_zh" and m["subtitle_kind"] == "generated"
        assert m["hard_probe"].endswith("|no")
