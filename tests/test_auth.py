"""账号注册登录、会话校验与访问控制测试。"""

from __future__ import annotations

import sqlite3
import time

from app import auth
from app.config import Settings, env_overrides

AUTH_OFF = {"auth_enabled": False}


def enable_auth(env):
    env.ctx.settings.save({"auth_enabled": True})


def test_auth_setting_default_and_env_override():
    assert Settings().auth_enabled is True
    assert env_overrides({"SUBHARBOR_AUTH_ENABLED": "false"})["auth_enabled"] is False
    assert env_overrides({"SUBHARBOR_AUTH_ENABLED": "1"})["auth_enabled"] is True


def test_auth_protects_api_and_allows_first_register(client, env):
    enable_auth(env)

    assert client.get("/api/health").status_code == 200
    status = client.get("/api/auth/status").json()
    assert status == {
        "enabled": True, "authenticated": False, "user": None,
        "has_users": False, "registration_open": True,
    }

    blocked = client.get("/api/dashboard")
    assert blocked.status_code == 401
    assert blocked.json()["code"] == "unauthorized"

    # 页面与静态资源仍放行，由前端展示登录页
    assert client.get("/").status_code == 200
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/api/docs").status_code == 401

    weak = client.post("/api/auth/register", json={"username": "admin", "password": "123"})
    assert weak.status_code == 400 and "密码" in weak.json()["detail"]
    bad_name = client.post("/api/auth/register", json={"username": "a", "password": "secret123"})
    assert bad_name.status_code == 400

    reg = client.post("/api/auth/register", json={"username": "admin", "password": "secret123"})
    assert reg.status_code == 200, reg.text
    body = reg.json()
    assert body["ok"] and body["user"]["username"] == "admin" and body["user"]["is_admin"] is True
    assert body["auth"]["authenticated"] is True
    assert client.cookies.get("subharbor_session")

    assert client.get("/api/dashboard").status_code == 200
    assert client.get("/api/docs").status_code == 200
    status = client.get("/api/auth/status").json()
    assert status["authenticated"] is True
    assert status["user"]["username"] == "admin"
    assert status["registration_open"] is False


def test_login_logout_flow_and_registration_closed(client, env):
    enable_auth(env)
    assert client.post("/api/auth/register", json={"username": "admin", "password": "secret123"}).status_code == 200

    assert client.post("/api/auth/logout").status_code == 200
    assert not client.cookies.get("subharbor_session")
    assert client.get("/api/dashboard").status_code == 401

    # 已有账号后，未登录不能再注册
    again = client.post("/api/auth/register", json={"username": "other", "password": "secret123"})
    assert again.status_code == 403

    wrong = client.post("/api/auth/login", json={"username": "admin", "password": "nope"})
    assert wrong.status_code == 401
    assert "用户名或密码错误" in wrong.json()["detail"]

    ok = client.post("/api/auth/login", json={"username": "ADMIN", "password": "secret123"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["user"]["username"] == "admin"
    assert client.get("/api/dashboard").status_code == 200

    # 已登录状态可以继续添加账号，非首个账号不是管理员
    second = client.post("/api/auth/register", json={"username": "family", "password": "secret456"})
    assert second.status_code == 200 and second.json()["user"]["is_admin"] is False
    assert client.get("/api/dashboard").status_code == 200

    dup = client.post("/api/auth/register", json={"username": "Family", "password": "secret789"})
    assert dup.status_code == 409


def test_change_password_and_session_rules(client, env):
    enable_auth(env)
    client.post("/api/auth/register", json={"username": "admin", "password": "secret123"})
    token = client.cookies.get("subharbor_session")
    assert token

    bad = client.post("/api/auth/password", json={"old_password": "wrong", "new_password": "newsecret456"})
    assert bad.status_code == 400 and "当前密码" in bad.json()["detail"]
    short = client.post("/api/auth/password", json={"old_password": "secret123", "new_password": "123"})
    assert short.status_code == 400

    # 另一个会话在改密后失效，当前会话保留
    _, other_token = auth.login_user(str(env.ctx.db_path), "admin", "secret123")
    assert auth.session_user(str(env.ctx.db_path), other_token) is not None

    changed = client.post("/api/auth/password", json={"old_password": "secret123", "new_password": "newsecret456"})
    assert changed.status_code == 200
    assert auth.session_user(str(env.ctx.db_path), other_token) is None
    assert auth.session_user(str(env.ctx.db_path), token) is not None
    assert client.get("/api/dashboard").status_code == 200

    client.cookies.clear()
    assert client.post("/api/auth/login", json={"username": "admin", "password": "secret123"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "admin", "password": "newsecret456"}).status_code == 200


def test_auth_can_be_disabled_again(client, env):
    enable_auth(env)
    assert client.get("/api/dashboard").status_code == 401
    env.ctx.settings.save(AUTH_OFF)
    assert client.get("/api/dashboard").status_code == 200
    status = client.get("/api/auth/status").json()
    assert status["enabled"] is False and status["authenticated"] is True
    assert client.post("/api/auth/password", json={"old_password": "x", "new_password": "yyyyyy"}).status_code == 401


def test_session_expiry_and_password_hash(env):
    stored = auth.hash_password("secret123")
    assert stored.startswith("pbkdf2_sha256$")
    assert stored != auth.hash_password("secret123")
    assert auth.verify_password("secret123", stored)
    assert not auth.verify_password("secret124", stored)
    assert not auth.verify_password("x", "garbage")

    db_path = str(env.ctx.db_path)
    user, token = auth.register_user(db_path, "tester", "secret123")
    assert user["is_admin"] is True
    assert auth.session_user(db_path, token)["username"] == "tester"
    assert auth.session_user(db_path, None) is None
    assert auth.session_user(db_path, "bogus") is None

    conn = sqlite3.connect(db_path)
    conn.execute(
        "UPDATE sessions SET expires_at = ? WHERE token_hash = ?", (time.time() - 10, auth._token_hash(token))
    )
    conn.commit()
    conn.close()
    assert auth.session_user(db_path, token) is None
    auth.logout(db_path, token)
