#!/usr/bin/env python3
"""Convert timestamped transcript segments to SRT.

Supports JSON from Whisper/OpenAI/faster-whisper-style outputs and CSV/TSV with
start,end,text columns.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any, Iterable


def srt_time(seconds: float) -> str:
    ms_total = int(round(max(0.0, float(seconds)) * 1000))
    ms = ms_total % 1000
    total_seconds = ms_total // 1000
    sec = total_seconds % 60
    minutes_total = total_seconds // 60
    minute = minutes_total % 60
    hour = minutes_total // 60
    return f"{hour:02d}:{minute:02d}:{sec:02d},{ms:03d}"


def clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text.replace(" ,", ",").replace(" .", ".")


def thai_wrap(text: str, max_chars: int) -> str:
    text = clean_text(text)
    if len(text) <= max_chars:
        return text

    parts = text.split(" ")
    if len(parts) > 1:
        lines: list[str] = []
        line = ""
        for part in parts:
            candidate = f"{line} {part}".strip()
            if line and len(candidate) > max_chars:
                lines.append(line)
                line = part
            else:
                line = candidate
        if line:
            lines.append(line)
        if len(lines) <= 2:
            return "\n".join(lines)
        return "\n".join([" ".join(lines[:-1]), lines[-1]])

    break_tokens = [" ", "，", ",", "。", ".", "?", "!", ":", ";"]
    candidates = []
    target = len(text) // 2
    min_pos = max(8, int(len(text) * 0.35))
    max_pos = min(len(text) - 8, int(len(text) * 0.65))
    for token in break_tokens:
        search_from = 0
        while True:
            idx = text.find(token, search_from)
            if idx < 0:
                break
            split = idx + len(token)
            if min_pos <= split <= max_pos:
                candidates.append(split)
            search_from = idx + len(token)
    if not candidates:
        return text
    split_at = min(candidates, key=lambda idx: abs(idx - target))
    return text[:split_at].strip() + "\n" + text[split_at:].strip()


def normalize_segment(item: dict[str, Any]) -> dict[str, Any] | None:
    start = item.get("start", item.get("start_time", item.get("from")))
    end = item.get("end", item.get("end_time", item.get("to")))
    text = item.get("text", item.get("transcript", item.get("caption", "")))
    if start is None or end is None:
        return None
    text = clean_text(text)
    if not text:
        return None
    return {"start": float(start), "end": float(end), "text": text}


def load_json(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(data, dict):
        if "segments" in data:
            raw = data["segments"]
        elif "chunks" in data:
            raw = data["chunks"]
        else:
            raw = [data]
    elif isinstance(data, list):
        raw = data
    else:
        raise ValueError("Unsupported JSON transcript shape")

    out = []
    for item in raw:
        if isinstance(item, dict):
            seg = normalize_segment(item)
            if seg:
                out.append(seg)
    return out


def load_table(path: Path) -> list[dict[str, Any]]:
    sample = path.read_text(encoding="utf-8-sig")[:2048]
    dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, dialect=dialect)
        return [seg for row in reader if (seg := normalize_segment(row))]


def load_segments(path: Path) -> list[dict[str, Any]]:
    if path.suffix.lower() in {".json", ".jsonl"}:
        return load_json(path)
    if path.suffix.lower() in {".csv", ".tsv"}:
        return load_table(path)
    raise ValueError("Input must be .json, .csv, or .tsv")


def merge_short_segments(segments: Iterable[dict[str, Any]], min_duration: float) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    for seg in segments:
        if merged and seg["end"] - seg["start"] < min_duration:
            merged[-1]["end"] = max(merged[-1]["end"], seg["end"])
            merged[-1]["text"] = clean_text(merged[-1]["text"] + " " + seg["text"])
        else:
            merged.append(dict(seg))
    return merged


def looks_like_words(segments: list[dict[str, Any]]) -> bool:
    if len(segments) < 6:
        return False
    short_text = sum(1 for seg in segments if len(seg["text"]) <= 14)
    short_time = sum(1 for seg in segments if seg["end"] - seg["start"] <= 1.4)
    return short_text / len(segments) > 0.7 and short_time / len(segments) > 0.7


def group_words(
    words: list[dict[str, Any]],
    max_chars: int,
    max_duration: float,
    gap: float,
) -> list[dict[str, Any]]:
    groups: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    def flush() -> None:
        nonlocal current
        if current and clean_text(current["text"]):
            current["text"] = clean_text(current["text"])
            groups.append(current)
        current = None

    for word in words:
        text = clean_text(word["text"])
        if not text:
            continue
        if current is None:
            current = {"start": word["start"], "end": word["end"], "text": text}
            continue

        candidate = clean_text(current["text"] + " " + text)
        too_long = len(candidate) > max_chars * 2
        too_slow = word["end"] - current["start"] > max_duration
        pause = word["start"] - current["end"] > gap
        ended_sentence = current["text"].endswith((".", "?", "!", "。", "…"))
        if pause or too_long or too_slow or ended_sentence:
            flush()
            current = {"start": word["start"], "end": word["end"], "text": text}
        else:
            current["end"] = word["end"]
            current["text"] = candidate
    flush()
    return groups


def write_srt(segments: list[dict[str, Any]], output: Path, max_chars: int) -> None:
    lines: list[str] = []
    last_end = 0.0
    index = 1
    for seg in segments:
        start = max(float(seg["start"]), last_end)
        end = max(float(seg["end"]), start + 0.2)
        text = thai_wrap(seg["text"], max_chars)
        lines.extend([str(index), f"{srt_time(start)} --> {srt_time(end)}", text, ""])
        last_end = end
        index += 1
    output.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert timestamped transcript segments to SRT.")
    parser.add_argument("input", type=Path, help="JSON/CSV/TSV transcript segments")
    parser.add_argument("--output", "-o", type=Path, help="Output .srt path")
    parser.add_argument("--language", default="th", help="Language hint; Thai wrapping is the default")
    parser.add_argument("--max-chars", type=int, default=34, help="Approximate max characters per subtitle line")
    parser.add_argument("--max-duration", type=float, default=5.5, help="Maximum duration when grouping word timestamps")
    parser.add_argument("--word-input", action="store_true", help="Treat input rows as word timestamps and group them into cues")
    parser.add_argument("--min-duration", type=float, default=0.45, help="Merge cues shorter than this duration")
    args = parser.parse_args()

    output = args.output or args.input.with_suffix(".srt")
    segments = load_segments(args.input)
    if not segments:
        raise SystemExit("No valid segments found.")
    segments.sort(key=lambda s: (s["start"], s["end"]))
    if args.word_input or looks_like_words(segments):
        segments = group_words(segments, args.max_chars, args.max_duration, gap=0.65)
    segments = merge_short_segments(segments, args.min_duration)
    write_srt(segments, output, args.max_chars)
    print(output)


if __name__ == "__main__":
    main()
