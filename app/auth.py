"""账号与登录会话：PBKDF2 密码哈希、SQLite 会话与 Cookie。"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from typing import Any

from . import db

COOKIE_NAME = "subharbor_session"
SESSION_TTL_SECONDS = 30 * 24 * 3600
PBKDF2_ITERATIONS = 240_000
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.\-\u4e00-\u9fff]{2,24}$")
PASSWORD_MIN = 6
PASSWORD_MAX = 128


class AuthError(Exception):
    """带 HTTP 状态码的账号错误。"""

    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS, dklen=32)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, rounds, salt_hex, digest_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(rounds), dklen=32
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _user_out(row: Any) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "username": row["username"],
        "is_admin": bool(row["is_admin"]),
        "created_at": row["created_at"],
        "last_login_at": row["last_login_at"],
    }


def _clean_username(raw: str) -> str:
    username = str(raw or "").strip()
    if not USERNAME_RE.fullmatch(username):
        raise AuthError("invalid_username", "用户名需为 2–24 位字母、数字、下划线、点、短横线或中文")
    return username


def _check_password(raw: str) -> str:
    password = str(raw or "")
    if len(password) < PASSWORD_MIN:
        raise AuthError("weak_password", f"密码至少 {PASSWORD_MIN} 位")
    if len(password) > PASSWORD_MAX:
        raise AuthError("weak_password", f"密码不能超过 {PASSWORD_MAX} 位")
    return password


def count_users(db_path: str) -> int:
    with db.session(db_path) as conn:
        return int(conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"])


def _create_session(conn, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = time.time()
    conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (_token_hash(token), user_id, now, now + SESSION_TTL_SECONDS),
    )
    return token


def register_user(db_path: str, username: str, password: str, *, allow_existing: bool = False) -> tuple[dict[str, Any], str]:
    """创建账号并登录；已有账号时只允许已登录用户继续添加。"""
    name = _clean_username(username)
    pwd = _check_password(password)
    with db.session(db_path) as conn:
        existing = int(conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"])
        if existing > 0 and not allow_existing:
            raise AuthError("closed", "已有账号，请直接登录", 403)
        if conn.execute("SELECT 1 FROM users WHERE username = ? COLLATE NOCASE", (name,)).fetchone():
            raise AuthError("exists", "用户名已存在", 409)
        now = time.time()
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, is_admin, created_at) VALUES (?, ?, ?, ?)",
            (name, hash_password(pwd), 1 if existing == 0 else 0, now),
        )
        user_id = int(cur.lastrowid)
        token = _create_session(conn, user_id)
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _user_out(row), token


def login_user(db_path: str, username: str, password: str) -> tuple[dict[str, Any], str]:
    name = str(username or "").strip()
    with db.session(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ? COLLATE NOCASE", (name,)).fetchone()
        if row is None or not verify_password(str(password or ""), row["password_hash"]):
            raise AuthError("invalid_credentials", "用户名或密码错误", 401)
        token = _create_session(conn, int(row["id"]))
        now = time.time()
        conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now, int(row["id"])))
        user = _user_out(row)
        user["last_login_at"] = now
        return user, token


def session_user(db_path: str, token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    digest = _token_hash(token)
    with db.session(db_path) as conn:
        row = conn.execute(
            "SELECT u.id, u.username, u.is_admin, u.created_at, u.last_login_at, s.expires_at "
            "FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ?",
            (digest,),
        ).fetchone()
        if row is None:
            return None
        if float(row["expires_at"]) < time.time():
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (digest,))
            return None
        return _user_out(row)


def logout(db_path: str, token: str | None) -> None:
    if not token:
        return
    with db.session(db_path) as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))


def change_password(db_path: str, user_id: int, old_password: str, new_password: str, *, keep_token: str | None = None) -> None:
    pwd = _check_password(new_password)
    with db.session(db_path) as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            raise AuthError("not_found", "账号不存在", 404)
        if not verify_password(str(old_password or ""), row["password_hash"]):
            raise AuthError("invalid_old_password", "当前密码不正确", 400)
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(pwd), user_id))
        if keep_token:
            conn.execute(
                "DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
                (user_id, _token_hash(keep_token)),
            )
        else:
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))


def set_session_cookie(response: Any, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME, token, max_age=SESSION_TTL_SECONDS, httponly=True, samesite="lax", path="/"
    )


def clear_session_cookie(response: Any) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")
