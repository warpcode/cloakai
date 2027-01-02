#!/usr/bin/env python3
"""Match path-scoped rule files against changed paths and emit hook JSON."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

RULE_DIRS = (".github/instructions", ".agents/rules", ".claude/rules")
COMMA_SPLIT_KEYS = frozenset({"applyTo", "globs"})
KEY_RE = re.compile(r"^(applyTo|globs|paths):[ \t]*(.*)$")
BLOCK_ITEM_RE = re.compile(r"^[ \t]*-[ \t]+(.*)$")
DOUBLE_QUOTE_ESCAPES = {
    '"': '"',
    "\\": "\\",
    "/": "/",
    " ": " ",
    "t": "\t",
    "n": "\n",
    "r": "\r",
    "a": "\a",
    "b": "\b",
    "f": "\f",
    "v": "\v",
    "0": "\0",
}


def _count_preceding_backslashes(text: str, index: int) -> int:
    count = 0
    pos = index - 1
    while pos >= 0 and text[pos] == "\\":
        count += 1
        pos -= 1
    return count


def _can_open_quote(text: str, index: int) -> bool:
    return index == 0 or text[index - 1] in (" ", "\t", "\n", "\r", "[", ",")


def strip_inline_comment(text: str) -> str:
    """Strip an unquoted YAML inline comment (# preceded by whitespace)."""
    quote = ""
    i = 0
    length = len(text)
    while i < length:
        ch = text[i]
        if quote == '"':
            if ch == '"' and _count_preceding_backslashes(text, i) % 2 == 0:
                quote = ""
        elif quote == "'":
            if ch == "'":
                if i + 1 < length and text[i + 1] == "'":
                    i += 2
                    continue
                quote = ""
        else:
            if ch in ('"', "'") and _can_open_quote(text, i):
                quote = ch
            elif ch == "#" and (i == 0 or text[i - 1].isspace()):
                return text[:i].strip()
        i += 1
    return text.strip()


def strip_comments_multiline(text: str) -> str:
    """Strip unquoted YAML comments across lines while tracking quote state."""
    out: list[str] = []
    quote = ""
    i = 0
    length = len(text)
    while i < length:
        ch = text[i]
        if quote == '"':
            out.append(ch)
            if ch == '"' and _count_preceding_backslashes(text, i) % 2 == 0:
                quote = ""
        elif quote == "'":
            if ch == "'":
                if i + 1 < length and text[i + 1] == "'":
                    out.append("''")
                    i += 2
                    continue
                out.append(ch)
                quote = ""
            else:
                out.append(ch)
        else:
            if ch in ('"', "'") and _can_open_quote(text, i):
                quote = ch
                out.append(ch)
            elif ch == "#" and (i == 0 or text[i - 1].isspace()):
                while i < length and text[i] != "\n":
                    i += 1
                continue
            else:
                out.append(ch)
        i += 1
    return "".join(out)


def _is_wrapped_in_quotes(text: str) -> tuple[str, bool]:
    s = text.strip()
    if len(s) < 2:
        return "", False
    if s[0] == '"' and s[-1] == '"':
        if _count_preceding_backslashes(s, len(s) - 1) % 2 == 0:
            i = 1
            while i < len(s) - 1:
                if s[i] == '"' and _count_preceding_backslashes(s, i) % 2 == 0:
                    return "", False
                i += 1
            return '"', True
    if s[0] == "'" and s[-1] == "'":
        i = 1
        while i < len(s) - 1:
            if s[i] == "'":
                if i + 1 < len(s) and s[i + 1] == "'":
                    i += 2
                    continue
                return "", False
            i += 1
        return "'", True
    return "", False


def unquote_scalar(text: str) -> str:
    """Remove matching outer YAML quotes and unescape quote contents."""
    s = text.strip()
    quote, wrapped = _is_wrapped_in_quotes(s)
    if not wrapped:
        return s
    inner = s[1:-1]
    if quote == "'":
        return inner.replace("''", "'")
    out: list[str] = []
    i = 0
    length = len(inner)
    while i < length:
        if inner[i] == "\\" and i + 1 < length and inner[i + 1] in DOUBLE_QUOTE_ESCAPES:
            out.append(DOUBLE_QUOTE_ESCAPES[inner[i + 1]])
            i += 2
        else:
            out.append(inner[i])
            i += 1
    return "".join(out)


def _find_char_class_end(glob: str, start: int) -> int | None:
    """Return index of closing ']' for '[' at start, or None if unclosed."""
    i = start + 1
    length = len(glob)
    if i < length and glob[i] in ("!", "^"):
        i += 1
    if i < length and glob[i] == "]":
        i += 1
    while i < length:
        if glob[i] == "]":
            return i
        i += 1
    return None


def find_matching_bracket(text: str, start: int) -> int | None:
    """Find the ']' matching '[' at start, respecting YAML quotes."""
    if start >= len(text) or text[start] != "[":
        return None
    depth = 0
    quote = ""
    i = start
    length = len(text)
    while i < length:
        ch = text[i]
        if quote == '"':
            if ch == '"' and _count_preceding_backslashes(text, i) % 2 == 0:
                quote = ""
        elif quote == "'":
            if ch == "'":
                if i + 1 < length and text[i + 1] == "'":
                    i += 2
                    continue
                quote = ""
        else:
            if ch in ('"', "'") and _can_open_quote(text, i):
                quote = ch
            elif ch == "[":
                if depth >= 1:
                    cc_end = _find_char_class_end(text, i)
                    if cc_end is not None:
                        i = cc_end + 1
                        continue
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    return None


def parse_flow_sequence(inner: str) -> list[str]:
    """Parse contents inside [...] strictly, requiring commas between items."""
    items: list[str] = []
    i = 0
    length = len(inner)

    while i < length:
        while i < length and inner[i].isspace():
            i += 1
        if i >= length:
            break
        if inner[i] == ",":
            i += 1
            continue

        start = i
        if inner[i] == '"':
            i += 1
            closed = False
            while i < length:
                if inner[i] == '"' and _count_preceding_backslashes(inner, i) % 2 == 0:
                    i += 1
                    closed = True
                    break
                i += 1
            if not closed:
                return []
            raw_item = inner[start:i]
            while i < length and inner[i].isspace():
                i += 1
            if i < length and inner[i] != ",":
                return []
        elif inner[i] == "'":
            i += 1
            closed = False
            while i < length:
                if inner[i] == "'":
                    if i + 1 < length and inner[i + 1] == "'":
                        i += 2
                        continue
                    i += 1
                    closed = True
                    break
                i += 1
            if not closed:
                return []
            raw_item = inner[start:i]
            while i < length and inner[i].isspace():
                i += 1
            if i < length and inner[i] != ",":
                return []
        else:
            brace = 0
            bracket = 0
            while i < length:
                ch = inner[i]
                if ch == "{":
                    brace += 1
                elif ch == "}" and brace > 0:
                    brace -= 1
                elif ch == "[":
                    cc_end = _find_char_class_end(inner, i)
                    if cc_end is not None:
                        i = cc_end + 1
                        continue
                    bracket += 1
                elif ch == "]" and bracket > 0:
                    bracket -= 1
                elif ch == "," and brace == 0 and bracket == 0:
                    break
                elif ch == "\n" and brace == 0 and bracket == 0:
                    break
                i += 1
            raw_item = inner[start:i].strip()
            if inner[i : i + 1] == "\n":
                j = i + 1
                while j < length and inner[j].isspace():
                    j += 1
                if j < length and inner[j] != ",":
                    return []

        tok = unquote_scalar(raw_item)
        if tok:
            items.append(tok)
        if i < length and inner[i] == ",":
            i += 1

    return items


def split_top_level_commas(text: str) -> list[str]:
    """Split a glob list string on commas outside {...} and [...]."""
    items: list[str] = []
    brace = 0
    bracket = 0
    buf: list[str] = []
    i = 0
    length = len(text)
    while i < length:
        ch = text[i]
        if ch == "{":
            brace += 1
            buf.append(ch)
        elif ch == "}" and brace > 0:
            brace -= 1
            buf.append(ch)
        elif ch == "[":
            cc_end = _find_char_class_end(text, i)
            if cc_end is not None:
                buf.append(text[i : cc_end + 1])
                i = cc_end + 1
                continue
            bracket += 1
            buf.append(ch)
        elif ch == "]" and bracket > 0:
            bracket -= 1
            buf.append(ch)
        elif ch == "," and brace == 0 and bracket == 0:
            tok = "".join(buf).strip()
            if tok:
                items.append(tok)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tok = "".join(buf).strip()
    if tok:
        items.append(tok)
    return items


def parse_frontmatter(text: str) -> tuple[list[str], str] | None:
    """Return (globs, body) for valid closed frontmatter, else None."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if not lines or lines[0] != "---":
        return None

    close_idx = None
    for idx in range(1, len(lines)):
        if lines[idx] == "---":
            close_idx = idx
            break
    if close_idx is None:
        return None

    fm_lines = lines[1:close_idx]
    body = "\n".join(lines[close_idx + 1 :])

    globs: list[str] = []
    in_block_list = False
    i = 0
    while i < len(fm_lines):
        raw_line = fm_lines[i]
        i += 1

        match = KEY_RE.match(raw_line)
        if match:
            in_block_list = False
            key = match.group(1)
            raw_val = match.group(2)
            val = strip_inline_comment(raw_val)
            if not val:
                in_block_list = True
                continue

            if val.startswith("["):
                close_pos = find_matching_bracket(val, 0)
                if close_pos == len(val) - 1:
                    globs.extend(parse_flow_sequence(val[1:-1]))
                    continue
                if close_pos is None:
                    buf = [raw_val.lstrip()]
                    while i < len(fm_lines):
                        buf.append(fm_lines[i])
                        i += 1
                        cleaned = strip_comments_multiline("\n".join(buf)).strip()
                        end_pos = find_matching_bracket(cleaned, 0)
                        if end_pos is not None:
                            if end_pos == len(cleaned) - 1:
                                globs.extend(parse_flow_sequence(cleaned[1:-1]))
                            break
                    continue

            scalar = unquote_scalar(val)
            if not scalar:
                continue
            if key in COMMA_SPLIT_KEYS:
                globs.extend(split_top_level_commas(scalar))
            else:
                globs.append(scalar)
            continue

        if in_block_list:
            stripped = raw_line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            item_match = BLOCK_ITEM_RE.match(raw_line)
            if item_match:
                item_val = strip_inline_comment(item_match.group(1))
                if item_val:
                    tok = unquote_scalar(item_val)
                    if tok:
                        globs.append(tok)
                continue
            in_block_list = False

    return globs, body


def _find_matching_brace(glob: str, start: int) -> tuple[int, list[str]] | None:
    """Find matching '}' and top-level comma-split alternatives."""
    depth = 0
    alts: list[str] = []
    seg_start = start + 1
    i = start
    length = len(glob)
    while i < length:
        ch = glob[i]
        if ch == "[":
            end = _find_char_class_end(glob, i)
            if end is not None:
                i = end + 1
                continue
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                alts.append(glob[seg_start:i])
                return i, alts
        elif ch == "," and depth == 1:
            alts.append(glob[seg_start:i])
            seg_start = i + 1
        i += 1
    return None


def _escape_char_class_body(body: str) -> str:
    """Escape regex metacharacters and set ops inside a [...] class."""
    out: list[str] = []
    length = len(body)
    for i, ch in enumerate(body):
        if i == 0 and ch == "]":
            out.append(r"\]")
        elif ch in ("\\", "[", "&", "|", "~"):
            out.append("\\" + ch)
        elif ch == "-" and (
            (i > 0 and body[i - 1] == "-")
            or (i + 1 < length and body[i + 1] == "-")
        ):
            out.append(r"\-")
        else:
            out.append(ch)
    return "".join(out)


def _glob_fragment_to_regex(glob: str) -> str:
    out: list[str] = []
    i = 0
    length = len(glob)
    while i < length:
        ch = glob[i]
        if ch == "*":
            if i + 1 < length and glob[i + 1] == "*":
                if i + 2 < length and glob[i + 2] == "/":
                    out.append("(?:.*/)?")
                    i += 3
                else:
                    out.append(".*")
                    i += 2
            else:
                out.append("[^/]*")
                i += 1
        elif ch == "?":
            out.append("[^/]")
            i += 1
        elif ch == "[":
            end = _find_char_class_end(glob, i)
            if end is None:
                out.append(r"\[")
                i += 1
            else:
                body = glob[i + 1 : end]
                if body.startswith(("!", "^")):
                    inner = body[1:]
                    escaped = _escape_char_class_body(inner)
                    if "/" not in inner and escaped.startswith("-"):
                        escaped = r"\-" + escaped[1:]
                    prefix = "[^" if "/" in inner else "[^/"
                    out.append(f"{prefix}{escaped}]")
                else:
                    out.append(f"[{_escape_char_class_body(body)}]")
                i = end + 1
        elif ch == "{":
            matched = _find_matching_brace(glob, i)
            if matched is not None and len(matched[1]) > 1:
                end, alts = matched
                compiled_alts = "|".join(_glob_fragment_to_regex(a) for a in alts)
                out.append(f"(?:{compiled_alts})")
                i = end + 1
            else:
                out.append(r"\{")
                i += 1
        elif ch == "}":
            out.append(r"\}")
            i += 1
        else:
            out.append(re.escape(ch))
            i += 1
    return "".join(out)


def glob_to_regex(glob: str) -> re.Pattern[str] | None:
    """Compile a path glob into an anchored regular expression."""
    try:
        return re.compile(rf"\A{_glob_fragment_to_regex(glob)}\Z")
    except re.error:
        return None


def parse_changed_paths(raw_bytes: bytes, nul_delimited: bool = False) -> list[str]:
    """Decode UTF-8 bytes lossily into deduplicated changed path strings."""
    text = raw_bytes.decode("utf-8", errors="replace")
    raw_items = text.split("\x00") if nul_delimited else text.splitlines()
    seen: set[str] = set()
    out: list[str] = []
    for item in raw_items:
        if not item or item in seen:
            continue
        seen.add(item)
        out.append(item)
    return out


def collect_injected_rules(changed_files: list[str], root: Path | None = None) -> str:
    """Return formatted injected rule sections matching changed_files."""
    base = root if root is not None else Path.cwd()
    sections: list[str] = []
    files = [f for f in changed_files if f]
    if not files:
        return ""

    for rel_dir in RULE_DIRS:
        rule_dir = base / rel_dir
        if not rule_dir.is_dir():
            continue
        for rule_file in sorted(rule_dir.iterdir()):
            if not rule_file.is_file():
                continue
            try:
                content = rule_file.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            parsed = parse_frontmatter(content)
            if parsed is None:
                continue
            globs, body = parsed
            matched = False
            for glob in globs:
                pattern = glob_to_regex(glob)
                if pattern is None:
                    continue
                if any(pattern.match(f) for f in files):
                    matched = True
                    break
            if matched:
                sections.append(f"[RULE: {rule_file.name}]\n{body}")

    return "\n\n".join(sections)


def main() -> int:
    nul = "--nul" in sys.argv[1:]
    changed = parse_changed_paths(sys.stdin.buffer.read(), nul_delimited=nul)
    injected = collect_injected_rules(changed)
    if injected:
        payload = {
            "hookSpecificOutput": {
                "additionalContext": f"Active Path Rules:\n\n{injected}"
            }
        }
        print(json.dumps(payload))
    else:
        print("{}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
