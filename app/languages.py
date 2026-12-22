"""语言判定：中文字幕标签与内容识别。"""

from __future__ import annotations

import os
import re
from pathlib import Path

from .config import Settings

CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
# 拉丁、西里尔、假名、谚文等非中文文字，用来计算中文占比
OTHER_LETTER_RE = re.compile(
    r"[A-Za-z\u00c0-\u024f\u0400-\u04ff\u0370-\u03ff\u0590-\u06ff"
    r"\u3040-\u30ff\u31f0-\u31ff\uac00-\ud7af]"
)

# 明确表示中文的语言标签
CHINESE_TAGS = {
    "zh", "zho", "chi", "chs", "cht", "cn", "sc", "tc", "chinese",
    "zh-cn", "zh-tw", "zh-hk", "zh-sg", "zh-hans", "zh-hant",
    "zh-cn-hans", "zh-tw-hant", "zh-hans-cn", "zh-hant-tw", "mandarin", "cmn", "yue",
    "中文", "中字", "中文字幕", "简体", "繁体", "简中", "繁中", "简体中文", "繁体中文",
    "简", "繁", "简英", "繁英", "中英", "中英双语", "双语",
    "chs&eng", "zh&en", "zh&eng", "chs&en",
}
# 明确表示非中文的语言标签：命中这些就不再读文件内容
NON_CHINESE_TAGS = {
    "en", "eng", "english", "ja", "jp", "jpn", "japanese", "ko", "kor", "korean",
    "fr", "fre", "fra", "french", "de", "ger", "deu", "german", "es", "spa", "spanish",
    "ru", "rus", "russian", "it", "ita", "italian", "pt", "por", "portuguese",
    "ar", "ara", "arabic", "th", "tha", "viet", "vi", "vie", "nld", "dut", "nl",
    "pl", "pol", "tr", "tur", "swe", "swe", "nor", "dan", "fin", "cze", "hun", "gre", "heb",
}

_TIMESTAMP_LINE_RE = re.compile(r"^\s*\d{1,2}:\d{2}:\d{2}[,.]\d{1,3}\s*-->\s*\d{1,2}:\d{2}:\d{2}[,.]\d{1,3}.*$", re.M)
_ASS_OVERRIDE_RE = re.compile(r"\{[^}]*\}")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_DIALOGUE_RE = re.compile(r"^Dialogue:\s*[^,]*,([^,]*),([^,]*),([^,]*),([^,]*),([^,]*),([^,]*),([^,]*),([^,]*),([^,]*),(.*)$", re.M)


def cjk_ratio(text: str) -> float:
    cjk = len(CJK_RE.findall(text))
    if cjk == 0:
        return 0.0
    other = len(OTHER_LETTER_RE.findall(text))
    return cjk / (cjk + other)


def strip_subtitle_markup(content: str) -> str:
    """去掉时间轴、序号、样式标签，只保留台词文本。"""
    if "[Script Info]" in content or "\nDialogue:" in content or content.lstrip().startswith("Dialogue:"):
        lines = []
        for line in content.splitlines():
            m = re.match(r"^Dialogue:\s*(?:[^,]*,){9}(.*)$", line)
            if m:
                lines.append(m.group(1))
        text = "\n".join(lines)
    else:
        text = _TIMESTAMP_LINE_RE.sub(" ", content)
        # 去掉纯数字序号行
        kept = []
        for line in text.splitlines():
            if line.strip().isdigit():
                continue
            if line.strip().upper().startswith(("WEBVTT", "NOTE ")):
                continue
            kept.append(line)
        text = "\n".join(kept)
    text = _ASS_OVERRIDE_RE.sub(" ", text)
    text = _HTML_TAG_RE.sub(" ", text)
    return text


def decode_subtitle_bytes(raw: bytes) -> str:
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        try:
            return raw.decode("utf-16")
        except UnicodeDecodeError:
            pass
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "big5"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def text_is_chinese(text: str, threshold: float = 0.15) -> bool:
    cleaned = strip_subtitle_markup(text)
    return cjk_ratio(cleaned) >= threshold


def subtitle_file_is_chinese(path: str | os.PathLike, threshold: float = 0.15) -> bool:
    """读取字幕文件头部判断是否为中文。读取失败按否处理。"""
    try:
        with open(path, "rb") as fh:
            raw = fh.read(262144)
    except OSError:
        return False
    if not raw:
        return False
    return text_is_chinese(decode_subtitle_bytes(raw), threshold)


def _split_tokens(rest: str) -> list[str]:
    tokens: list[str] = []
    for chunk in re.split(r"[.&+,_\s]+", rest.lower()):
        chunk = chunk.strip()
        if chunk:
            tokens.append(chunk)
    # 还原被 "_" 拆开的 zh-cn 形式（上面按 _ 切分后变成 zh / cn）
    normalized = rest.lower().replace("_", "-")
    if normalized and normalized not in tokens:
        tokens.append(normalized)
    return tokens


def subtitle_rest_is_chinese(rest: str) -> tuple[bool, bool]:
    """根据文件名里视频名之后的部分判断。

    返回 (是否中文, 是否带明确语言标签)。
    """
    lowered = rest.strip(" .-_").lower()
    if not lowered:
        return False, False
    tokens = _split_tokens(rest)
    if any(tok in CHINESE_TAGS for tok in tokens):
        return True, True
    if lowered in CHINESE_TAGS:
        return True, True
    # "chs&eng" 这类组合
    parts = [p for p in re.split(r"[&+,_\s]+", lowered) if p]
    if any(p in CHINESE_TAGS for p in parts):
        return True, True
    if any(tok in NON_CHINESE_TAGS for tok in tokens) or lowered in NON_CHINESE_TAGS:
        return False, True
    return False, False


def find_chinese_subtitle(
    directory: str,
    stem: str,
    candidate_names: list[str],
    settings: Settings,
    threshold: float = 0.15,
) -> tuple[str, str] | None:
    """在同目录字幕文件中寻找中文字幕。

    candidate_names 为该目录下全部文件名。返回 (字幕路径, 判定方式 tagged|content)。
    """
    prefix = (stem + ".").casefold()
    sub_exts = settings.subtitle_extensions
    tagged: list[str] = []
    untagged: list[str] = []

    for name in sorted(candidate_names):
        folded = name.casefold()
        if name == stem or not folded.startswith(prefix):
            continue
        if name.lower() == (stem + settings.output_suffix).lower():
            # 我们自己生成的文件天然是中文，仍然按正常规则参与判定
            pass
        name_ext = os.path.splitext(name)[1].lower()
        if name_ext not in sub_exts:
            continue
        rest = name[len(stem) + 1: len(name) - len(name_ext)]
        is_zh, has_tag = subtitle_rest_is_chinese(rest)
        if is_zh:
            tagged.append(name)
        elif not has_tag:
            untagged.append(name)

    full_path = lambda n: os.path.join(directory, n)  # noqa: E731
    if tagged:
        return full_path(tagged[0]), "tagged"

    for name in untagged:
        path = full_path(name)
        try:
            if not os.path.isfile(path):
                continue
        except OSError:
            continue
        if subtitle_file_is_chinese(path, threshold):
            return path, "content"
    return None


SUBTITLE_SUBDIRS = ("Subs", "Sub", "Subtitles", "Subtitle", "subs", "subtitles", "sub")


def find_video_chinese_subtitle(video_path: str, settings: Settings) -> tuple[str, str] | None:
    """在视频同目录及常见字幕子目录中查找中文字幕。"""
    video = Path(video_path)
    directory = os.path.dirname(video_path) or "."
    stem = video.stem
    try:
        names = os.listdir(directory)
    except OSError:
        names = []
    hit = find_chinese_subtitle(directory, stem, names, settings)
    if hit is not None:
        return hit
    for sub in SUBTITLE_SUBDIRS:
        subdir = os.path.join(directory, sub)
        if not os.path.isdir(subdir):
            continue
        try:
            sub_names = os.listdir(subdir)
        except OSError:
            continue
        hit = find_chinese_subtitle(subdir, stem, sub_names, settings)
        if hit is not None:
            return hit
    return None


def list_zh_subtitle_for_video(video_path: str, settings: Settings) -> tuple[str, str] | None:
    return find_video_chinese_subtitle(video_path, settings)


# 粤语特有高频字，用来判断中文转写里是否夹带粤语对白（含粤语/普通话混合片）
_CANTONESE_CHARS = set("嘅唔咗佢哋啲喺嚟嘢咁咩嗰冇睇搵揸踎㗎啱乜攞嗌畀")


def cantonese_char_count(text: str) -> int:
    return sum(1 for ch in str(text or "") if ch in _CANTONESE_CHARS)


def looks_like_cantonese(text: str) -> bool:
    count = cantonese_char_count(text)
    if count >= 3:
        return True
    return count >= 2 and len(str(text or "")) <= 40
