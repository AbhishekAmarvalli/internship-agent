"""Best-effort pure-Python PDF text extractor (fallback when pypdf is absent)."""
from __future__ import annotations

import re
import zlib

from ..textutil import clean_text

_STREAM_RE = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.DOTALL)
_STRING_RE = re.compile(
    r"\((?P<lit>(?:\\.|[^\\()])*)\)|<(?P<hex>[0-9A-Fa-f\s]+)>",
    re.DOTALL,
)
_ESCAPES = {
    "n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f",
    "(": "(", ")": ")", "\\": "\\",
}


def _unescape_literal(raw: str) -> str:
    out: list[str] = []
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        i += 1
        if i >= n:
            break
        nxt = raw[i]
        if nxt in _ESCAPES:
            out.append(_ESCAPES[nxt])
            i += 1
        elif nxt in "\r\n":
            # line continuation
            i += 1
            if nxt == "\r" and i < n and raw[i] == "\n":
                i += 1
        elif nxt.isdigit():
            oct_digits = raw[i : i + 3]
            m = re.match(r"[0-7]{1,3}", oct_digits)
            if m:
                out.append(chr(int(m.group(0), 8)))
                i += len(m.group(0))
            else:
                i += 1
        else:
            out.append(nxt)
            i += 1
    return "".join(out)


def _decode_hex(hex_str: str) -> str:
    cleaned = re.sub(r"\s+", "", hex_str)
    if len(cleaned) % 2:
        cleaned += "0"
    try:
        data = bytes.fromhex(cleaned)
    except ValueError:
        return ""
    if data.startswith(b"\xfe\xff"):
        try:
            return data[2:].decode("utf-16-be", errors="ignore")
        except Exception:
            return ""
    try:
        text = data.decode("utf-16-be") if b"\x00" in data[:2] else data.decode("latin-1")
    except Exception:
        text = data.decode("latin-1", errors="ignore")
    return "".join(ch for ch in text if ch.isprintable() or ch in "\n\t ")


def _text_from_stream(content: bytes) -> str:
    s = content.decode("latin-1", errors="ignore")
    parts: list[str] = []
    # Only look inside text objects (BT ... ET).
    for block in re.findall(r"BT(.*?)ET", s, re.DOTALL):
        for m in _STRING_RE.finditer(block):
            if m.group("lit") is not None:
                parts.append(_unescape_literal(m.group("lit")))
            elif m.group("hex") is not None:
                parts.append(_decode_hex(m.group("hex")))
            parts.append(" ")
        # Line-break operators roughly map to new lines.
        block_tail = re.sub(r"\((?:[^()\\]|\\.)*\)|<[0-9A-Fa-f\s]+>", " ", block)
        breaks = len(re.findall(r"(?:\bT[dD*]|\bET\b|')", block_tail))
        parts.append("\n" * max(1, min(breaks, 4)))
    return "".join(parts)


def extract_pdf_text(data: bytes) -> str:
    """Extract text from uncompressed or FlateDecode PDF content streams.

    This is a fallback for simple text PDFs (like LinkedIn's export). For the
    best results install pypdf (see requirements-optional.txt).
    """
    out: list[str] = []
    for raw_stream in _STREAM_RE.findall(data):
        candidates = [raw_stream]
        try:
            candidates.insert(0, zlib.decompress(raw_stream))
        except zlib.error:
            try:
                candidates.insert(0, zlib.decompress(raw_stream.strip(b"\r\n")))
            except zlib.error:
                pass
        for cand in candidates:
            if b"BT" not in cand and b"Tj" not in cand and b"TJ" not in cand:
                continue
            text = _text_from_stream(cand)
            if text.strip():
                out.append(text)
                break
    return clean_text("\n".join(out))
