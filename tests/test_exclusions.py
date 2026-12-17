"""排除规则匹配、扫描过滤与任务拦截测试。"""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from pydantic import ValidationError

from app import db
from app.config import Settings, env_overrides
from app.exclusions import ExclusionMatcher, normalize_rule
from app.scanner import LibraryScanner
from tests.conftest import Env, write_video


def make_scanner(env: Env) -> LibraryScanner:
    scanner = LibraryScanner(env.ctx)
    env.ctx.scanner = scanner
    return scanner


def media(env: Env) -> dict[str, dict]:
    with db.session(str(env.ctx.db_path)) as conn:
        rows = conn.execute("SELECT * FROM media").fetchall()
    return {os.path.basename(r["path"]): dict(r) for r in rows}


def tasks(env: Env) -> dict[str, dict]:
    with db.session(str(env.ctx.db_path)) as conn:
        rows = conn.execute("SELECT * FROM tasks").fetchall()
    return {os.path.basename(r["video_path"]): dict(r) for r in rows}


def scan(client) -> dict:
    resp = client.post("/api/scan", json={})
    assert resp.status_code == 200, resp.text
    return resp.json()


class TestExclusionMatcher:
    def test_absolute_relative_and_glob_rules(self, tmp_path: Path):
        media = tmp_path / "media"
        matcher = ExclusionMatcher(
            [
                str(media / "movies" / "skip"),
                "*.sample.mkv",
                "movies/Subs",
                "trailers",
                "/media/预告片",
            ],
            [str(media)],
        )
        assert matcher.matches(str(media / "movies" / "skip" / "a.mkv"))
        assert matcher.matches(str(media / "movies" / "skip" / "deep" / "b.mkv"))
        assert matcher.matches(str(media / "movies" / "x.SAMPLE.MKV"))
        assert matcher.matches(str(media / "movies" / "Subs" / "c.mkv"))
        assert matcher.matches(str(media / "trailers" / "d.mp4"))
        assert matcher.matches("/media/预告片/e.mkv")
        assert not matcher.matches(str(media / "movies" / "skipper.mkv"))
        assert not matcher.matches(str(media / "movies" / "keep.mkv"))
        assert not matcher.matches("/media/other/预告片/e.mkv")

    def test_normalize_and_settings_validation(self):
        assert normalize_rule(r"movies\skip\\") == "movies/skip"
        assert normalize_rule("/") == ""
        assert normalize_rule("") == ""

        settings = Settings(exclude_patterns=[r"movies\skip\\", " movies/skip ", "*.Sample.mkv", " "])
        assert settings.exclude_patterns == ["movies/skip", "*.Sample.mkv"]
        with pytest.raises(ValidationError):
            Settings(exclude_patterns=["/"])
        assert env_overrides({"SUBHARBOR_EXCLUDE_PATTERNS": "trailers, *.sample.mkv"}) == {
            "exclude_patterns": ["trailers", "*.sample.mkv"],
        }


class TestScannerExclusions:
    def test_scan_skips_excluded_folder_and_files(self, env: Env):
        scanner = make_scanner(env)
        movies = env.media / "movies"
        write_video(movies / "keep.mkv")
        write_video(movies / "skip" / "inside.mkv")
        write_video(movies / "nested" / "skip" / "deep.mkv")
        write_video(movies / "sample.sample.mkv")
        write_video(movies / "Subs" / "hidden.mkv")
        env.ctx.settings.save({
            "exclude_patterns": ["skip", "*.sample.mkv", str(movies / "Subs")],
        })

        result = scanner.scan("test")
        assert result["ok"] and not result["busy"]
        assert result["videos_found"] == 1
        assert result["queued"] == 1
        assert set(media(env)) == {"keep.mkv"}
        assert set(tasks(env)) == {"keep.mkv"}

    def test_exclusion_cleans_records_and_removal_rediscovers(self, env: Env):
        scanner = make_scanner(env)
        movies = env.media / "movies"
        write_video(movies / "keep.mkv")
        write_video(movies / "drop.mkv")
        scanner.scan("test")
        assert set(media(env)) == {"keep.mkv", "drop.mkv"}
        assert set(tasks(env)) == {"keep.mkv", "drop.mkv"}

        env.ctx.settings.save({"exclude_patterns": ["drop.mkv"]})
        applied = scanner.apply_exclusions()
        assert applied == {"ok": True, "removed": 1, "running": 0}
        assert set(media(env)) == {"keep.mkv"}
        assert set(tasks(env)) == {"keep.mkv"}

        again = scanner.scan("test")
        assert again["videos_found"] == 1 and again["queued"] == 0
        assert set(media(env)) == {"keep.mkv"} and set(tasks(env)) == {"keep.mkv"}

        env.ctx.settings.save({"exclude_patterns": []})
        removed_rules = scanner.scan("test")
        assert removed_rules["videos_found"] == 2 and removed_rules["new"] == 1
        assert removed_rules["queued"] == 1
        assert set(media(env)) == {"keep.mkv", "drop.mkv"}
        assert tasks(env)["drop.mkv"]["status"] == "queued"

    def test_manual_enqueue_rejects_excluded_path(self, env: Env, client):
        movie = write_video(env.media / "movies" / "blocked.mkv")
        env.ctx.settings.save({"exclude_patterns": ["blocked.mkv"]})
        resp = client.post("/api/tasks", json={"video_path": str(movie)})
        assert resp.status_code == 403
        assert "排除" in resp.json()["detail"]


class TestApiExclusions:
    def test_put_settings_applies_exclusion_immediately(self, env: Env, client):
        client.post("/api/queue/pause")
        movie = write_video(env.media / "movies" / "drop.mkv")
        scan(client)
        assert client.get("/api/media", params={"status": "all"}).json()["total"] == 1
        assert client.get("/api/tasks").json()["total"] == 1

        resp = client.put("/api/settings", json={"exclude_patterns": [str(movie)]})
        assert resp.status_code == 200, resp.text
        expected = str(movie).replace("\\", "/")
        assert resp.json()["settings"]["exclude_patterns"] == [expected]
        assert client.get("/api/media", params={"status": "all"}).json()["total"] == 0
        assert client.get("/api/tasks").json()["total"] == 0

        # 已排除的扫描不再发现，手动入队/重试均被拒绝
        res = scan(client)
        assert res["videos_found"] == 0 and res["queued"] == 0
        assert client.post("/api/tasks", json={"video_path": str(movie)}).status_code == 403

        bad = client.put("/api/settings", json={"exclude_patterns": ["/"]})
        assert bad.status_code == 422

    def test_pipeline_skips_excluded_task(self, env: Env, client):
        client.post("/api/queue/pause")
        movie = write_video(env.media / "movies" / "race.mkv")
        scan(client)
        # 绕过 API 直接写入设置，模拟任务入队后规则才生效
        env.ctx.settings.save({"exclude_patterns": ["race.mkv"]})
        client.post("/api/queue/resume")
        task = client.get("/api/tasks").json()["items"][0]
        deadline = time.time() + 6
        row = task
        while time.time() < deadline and row["status"] not in ("canceled", "done", "failed"):
            row = client.get(f"/api/tasks/{task['id']}").json()
            time.sleep(0.05)
        assert row["status"] == "canceled" and "排除" in row["message"]
        assert env.fake.extract_calls == []
        assert media(env) == {}
        assert not (env.media / "movies" / "race.zh.srt").exists()

    def test_running_task_canceled_when_excluded(self, env: Env, client):
        def blocker(audio_path, on_progress, abort_check):
            deadline = time.time() + 10
            while time.time() < deadline:
                abort_check()
                time.sleep(0.05)

        env.fake.transcribe_hook = blocker
        movie = write_video(env.media / "movies" / "running.mkv")
        scan(client)
        task = client.get("/api/tasks").json()["items"][0]
        deadline = time.time() + 6
        while time.time() < deadline:
            task = client.get(f"/api/tasks/{task['id']}").json()
            if task["status"] == "running":
                break
            time.sleep(0.05)
        assert task["status"] == "running"

        resp = client.put("/api/settings", json={"exclude_patterns": [str(movie)]})
        assert resp.status_code == 200
        deadline = time.time() + 8
        while time.time() < deadline:
            task = client.get(f"/api/tasks/{task['id']}").json()
            if task["status"] == "canceled":
                break
            time.sleep(0.05)
        assert task["status"] == "canceled"
        assert media(env) == {}
        assert not (env.media / "movies" / "running.zh.srt").exists()
