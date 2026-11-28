#!/usr/bin/env python3
import json
import re
import sys
from pathlib import Path

KANA = re.compile(r"[぀-ヿｦ-ﾟ]")
HAN = re.compile(r"[㐀-鿿]")
LATIN = re.compile(r"[A-Za-z]")

NOISE = [
    re.compile(r"```.*?```", re.DOTALL),
    re.compile(r"~~~.*?~~~", re.DOTALL),
    re.compile(r"`[^`\n]*`"),
    re.compile(r"\]\([^)]*\)"),
    re.compile(r"https?://\S+"),
    re.compile(r"[\w.~-]*[/\\][\w./\\~:-]+"),
    re.compile(r"<[^>\n]+>"),
]

MIN_LATIN = 40
LATIN_RATIO = 3
MIN_HAN_WITHOUT_KANA = 20

REWRITE_REASON = (
    "直前の返答が日本語ではありません。同じ内容を日本語で書き直してください。"
    "コード、コマンド、識別子、固有名詞は原文のままで構いません。"
)
INTERIM_REASON = (
    "このターンの途中の報告に日本語ではない文がありました。"
    "以後の報告と返答は日本語で書いてください。この指摘への返答は日本語の 1 文で十分です。"
)


def main() -> None:
    raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    payload = json.loads(raw) if raw.strip() else {}
    if payload.get("stop_hook_active"):
        return

    texts = read_turn_texts(payload.get("transcript_path"))
    final = payload.get("last_assistant_message")
    if not isinstance(final, str):
        final = texts[-1] if texts else ""
    interim = [t for t in texts if t.strip() != final.strip()]

    if is_not_japanese(final):
        block(REWRITE_REASON)
    elif any(is_not_japanese(t) for t in interim):
        block(INTERIM_REASON)


def read_turn_texts(transcript_path: object) -> list[str]:
    if not isinstance(transcript_path, str):
        return []
    path = Path(transcript_path)
    if not path.is_file():
        return []
    texts: list[str] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("isSidechain"):
            continue
        if is_user_prompt(entry):
            texts = []
        elif entry.get("type") == "assistant":
            texts.extend(extract_texts(entry))
    return texts


def is_user_prompt(entry: dict) -> bool:
    if entry.get("type") != "user" or entry.get("isMeta"):
        return False
    content = entry.get("message", {}).get("content")
    if isinstance(content, str):
        return True
    if isinstance(content, list):
        return not any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content)
    return False


def extract_texts(entry: dict) -> list[str]:
    content = entry.get("message", {}).get("content")
    if isinstance(content, str):
        return [content]
    if not isinstance(content, list):
        return []
    return [b["text"] for b in content if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)]


def is_not_japanese(text: str) -> bool:
    prose = strip_noise(text)
    kana = len(KANA.findall(prose))
    han = len(HAN.findall(prose))
    latin = len(LATIN.findall(prose))
    if kana == 0 and han >= MIN_HAN_WITHOUT_KANA:
        return True
    return latin >= MIN_LATIN and latin > LATIN_RATIO * (kana + han)


def strip_noise(text: str) -> str:
    for pattern in NOISE:
        text = pattern.sub(" ", text)
    return text


def block(reason: str) -> None:
    sys.stdout.buffer.write(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False).encode("utf-8"))


if __name__ == "__main__":
    main()
