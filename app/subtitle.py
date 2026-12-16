"""SRT 字幕构建与翻译文本清理。"""

from __future__ import annotations

import re
from dataclasses import dataclass

WS_RE = re.compile(r"\s+")


@dataclass
class Segment:
    start: float
    end: float
    text: str
    translated: str | None = None


def clean_line(text: str) -> str:
    """把单条台词压成一行，去掉多余空白与首尾引号。"""
    value = WS_RE.sub(" ", str(text or "")).strip()
    value = value.strip("\u200b\ufeff")
    return value


def format_timestamp(seconds: float) -> str:
    total_ms = int(round(max(0.0, float(seconds)) * 1000))
    ms = total_ms % 1000
    total_s = total_ms // 1000
    s = total_s % 60
    m = (total_s // 60) % 60
    h = total_s // 3600
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_srt(segments: list[Segment], bilingual: bool = False) -> str:
    """生成标准 SRT。自动修正零长度/重叠时间段，丢弃空台词。"""
    prepared: list[tuple[float, float, str, str | None]] = []
    for seg in segments:
        text = clean_line(seg.text)
        translated = clean_line(seg.translated) if seg.translated else ""
        if bilingual and translated:
            body = f"{text}\n{translated}" if translated != text else text
        else:
            body = translated or text
        if not body.replace("\n", "").strip():
            continue
        start = max(0.0, float(seg.start))
        end = max(0.0, float(seg.end))
        prepared.append((start, end, body, translated or None))

    prepared.sort(key=lambda item: (item[0], item[1]))
    blocks: list[str] = []
    index = 1
    for i, (start, end, body, _translated) in enumerate(prepared):
        if end <= start:
            end = start + 0.5
        # 避免与下一条重叠
        if i + 1 < len(prepared):
            next_start = prepared[i + 1][0]
            if next_start > start + 0.05 and end > next_start:
                end = next_start
            elif next_start <= start:
                # 同一时间点起始：保持自身最短 0.2 秒，稍后由排序稳定
                end = max(end, start + 0.2)
        blocks.append(f"{index}\n{format_timestamp(start)} --> {format_timestamp(end)}\n{body}\n")
        index += 1
    return "\n".join(blocks)


def strip_translation_noise(text: str) -> str:
    """清理小模型偶尔带出的前缀/引号/编号。"""
    value = clean_line(text)
    value = re.sub(r"^(?:译文|翻译|Translation)\s*[:：]\s*", "", value, flags=re.I)
    value = re.sub(r"^\[\d+\]\s*", "", value)
    return value.strip().strip("`").strip()
