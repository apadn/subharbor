"""媒体排除规则：文件夹、文件名或通配符匹配。"""

from __future__ import annotations

import os
import posixpath
import re
from functools import lru_cache
from typing import Pattern, Sequence

_DRIVE_RE = re.compile(r"^[A-Za-z]:/")


def normalize_rule(raw: str) -> str:
    """规范化单条规则；空规则或根目录返回空字符串。"""
    text = str(raw).strip().replace("\\", "/")
    if not text:
        return ""
    text = posixpath.normpath(text)
    if text in ("", ".", "/"):
        return ""
    return text


@lru_cache(maxsize=1024)
def _glob_regex(pattern: str) -> Pattern[str]:
    out = ["^"]
    i, n = 0, len(pattern)
    while i < n:
        ch = pattern[i]
        i += 1
        if ch == "*":
            if i < n and pattern[i] == "*":
                while i < n and pattern[i] == "*":
                    i += 1
                out.append(".*")
            else:
                out.append("[^/]*")
        elif ch == "?":
            out.append("[^/]")
        elif ch == "[":
            j = i
            if j < n and pattern[j] in ("!", "^"):
                j += 1
            if j < n and pattern[j] == "]":
                j += 1
            while j < n and pattern[j] != "]":
                j += 1
            if j >= n:
                out.append(r"\[")
            else:
                stuff = pattern[i:j]
                if stuff.startswith("!"):
                    stuff = "^" + stuff[1:]
                out.append("[" + stuff + "]")
                i = j + 1
        else:
            out.append(re.escape(ch))
    out.append("$")
    return re.compile("".join(out), re.IGNORECASE)


def _norm_path(path: str) -> str:
    text = str(path).strip().replace("\\", "/")
    if text.startswith("/") or _DRIVE_RE.match(text):
        return posixpath.normpath(text)
    return posixpath.normpath(os.path.abspath(path).replace("\\", "/"))


def _is_abs(rule: str) -> bool:
    return rule.startswith("/") or bool(_DRIVE_RE.match(rule))


def _ancestors(path: str) -> list[str]:
    """返回从根到自身的路径前缀列表（含自身）。"""
    if path.startswith("/"):
        parts = [p for p in path.split("/") if p]
        out: list[str] = []
        acc = ""
        for part in parts:
            acc += "/" + part
            out.append(acc)
        return out
    if _DRIVE_RE.match(path):
        drive, rest = path[:2], path[2:]
        parts = [p for p in rest.split("/") if p]
        out = []
        acc = drive
        for part in parts:
            acc += "/" + part
            out.append(acc)
        return out
    parts = [p for p in path.split("/") if p]
    out = []
    acc = ""
    for part in parts:
        acc = part if not acc else f"{acc}/{part}"
        out.append(acc)
    return out


def _relative_to(path: str, root: str) -> str | None:
    if path == root:
        return ""
    prefix = root.rstrip("/") + "/"
    if path.startswith(prefix):
        return path[len(prefix):]
    return None


class ExclusionMatcher:
    """按配置规则判断路径是否应被排除。"""

    def __init__(self, patterns: Sequence[str] = (), media_roots: Sequence[str] = ()):
        self.rules: list[tuple[bool, bool, Pattern[str]]] = []
        for raw in patterns or ():
            rule = normalize_rule(raw)
            if not rule:
                continue
            self.rules.append((_is_abs(rule), "/" in rule, _glob_regex(rule)))
        self.roots = sorted(
            {_norm_path(r) for r in (media_roots or ()) if str(r).strip()},
            key=len, reverse=True,
        )

    def __bool__(self) -> bool:
        return bool(self.rules)

    def matches(self, path: str) -> bool:
        if not self.rules:
            return False
        norm = _norm_path(path)
        ancestors = _ancestors(norm)

        rel_info: list[tuple[str, list[str]]] = []
        for root in self.roots:
            rel = _relative_to(norm, root)
            if rel is None:
                continue
            rel_ancestors = _ancestors(rel) if rel else []
            rel_info.append((rel, rel_ancestors))
            if rel:
                # 命中更具体的媒体目录后无需继续尝试父级根目录
                break

        for absolute, has_slash, regex in self.rules:
            if absolute:
                if any(regex.match(anc) for anc in ancestors):
                    return True
            elif not has_slash:
                if rel_info:
                    for rel, _ in rel_info:
                        if rel and any(regex.match(seg) for seg in rel.split("/")):
                            return True
                else:
                    if any(seg and regex.match(seg) for seg in norm.split("/")):
                        return True
            else:
                for _rel, rel_ancestors in rel_info:
                    if any(regex.match(anc) for anc in rel_ancestors):
                        return True
        return False


def is_excluded(path: str, patterns: Sequence[str], media_roots: Sequence[str] = ()) -> bool:
    return ExclusionMatcher(patterns, media_roots).matches(path)

