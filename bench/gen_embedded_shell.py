"""Single-source UIX generator and drift checker (W07).

Keeps `studio_shell_uix()` in `packages/workbench/src/shell.agni` byte-for-byte
identical to `packages/workbench/ui/studio_shell.uix`.

Usage:
  python bench/gen_embedded_shell.py --check   # exit 0 if exact match, else unified diff + exit 1
  python bench/gen_embedded_shell.py --write   # regenerate return literal in shell.agni
"""
from __future__ import annotations

import argparse
import ast
import difflib
import pathlib
import re
import sys

FUNC_PATTERN = re.compile(
    r"(pub fn studio_shell_uix\(\): StringView \{\r?\n    return )(.*?)(;\r?\n\})",
    re.DOTALL,
)


def encode_agni_uix_expr(uix_text: str) -> str:
    """Encodes UTF-8 UIX text into Agni's concatenated string literal expression."""
    normalized = uix_text.replace("\r\n", "\n").replace("\r", "\n")
    parts: list[str] = []
    for line in normalized.splitlines(keepends=True):
        escaped = (
            line.replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("\n", "\\n")
            .replace("\r", "\\r")
            .replace("\t", "\\t")
        )
        parts.append(f'"{escaped}"')
    if not parts:
        return '""'
    return " + ".join(parts)


def decode_agni_concat_expr(expr: str) -> str:
    """Decodes an Agni `+`-concatenated double-quoted string literal expression."""
    chunks: list[str] = []
    i = 0
    n = len(expr)
    while i < n:
        while i < n and expr[i] in " \t\r\n+":
            i += 1
        if i >= n:
            break
        if expr[i] != '"':
            raise ValueError(f"expected '\"' at offset {i} in studio_shell_uix expression")
        start = i
        i += 1
        while i < n:
            ch = expr[i]
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                i += 1
                break
            i += 1
        raw_lit = expr[start:i]
        chunks.append(ast.literal_eval(raw_lit))
    return "".join(chunks)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check or generate embedded studio_shell_uix() in shell.agni.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="Fail if shell.agni drifts from studio_shell.uix.")
    group.add_argument("--write", action="store_true", help="Rewrite shell.agni from studio_shell.uix.")
    args = parser.parse_args()

    mode_write = args.write
    repo_root = pathlib.Path(__file__).resolve().parent.parent
    uix_path = repo_root / "packages" / "workbench" / "ui" / "studio_shell.uix"
    shell_path = repo_root / "packages" / "workbench" / "src" / "shell.agni"

    if not uix_path.is_file():
        print(f"ERROR: missing UIX source: {uix_path}", file=sys.stderr)
        return 1
    if not shell_path.is_file():
        print(f"ERROR: missing shell.agni: {shell_path}", file=sys.stderr)
        return 1

    uix_text = uix_path.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\r", "\n")
    shell_text = shell_path.read_text(encoding="utf-8")

    match = FUNC_PATTERN.search(shell_text)
    if not match:
        print("ERROR: could not locate `pub fn studio_shell_uix(): StringView` in shell.agni", file=sys.stderr)
        return 1

    if mode_write:
        new_expr = encode_agni_uix_expr(uix_text)
        updated = shell_text[: match.start(2)] + new_expr + shell_text[match.end(2) :]
        shell_path.write_text(updated, encoding="utf-8", newline="")
        print(f"WROTE: {shell_path} from {uix_path} ({len(uix_text)} bytes)")
        return 0

    embedded_text = decode_agni_concat_expr(match.group(2))
    if embedded_text == uix_text:
        print(f"OK: studio_shell.uix matches embedded studio_shell_uix() byte-for-byte ({len(uix_text)} bytes)")
        return 0

    diff = "".join(
        difflib.unified_diff(
            uix_text.splitlines(keepends=True),
            embedded_text.splitlines(keepends=True),
            fromfile="packages/workbench/ui/studio_shell.uix",
            tofile="packages/workbench/src/shell.agni::studio_shell_uix()",
        )
    )
    print("FAIL: embedded studio_shell_uix() drifted from packages/workbench/ui/studio_shell.uix!", file=sys.stderr)
    print(diff, file=sys.stderr)
    print("Run: python bench/gen_embedded_shell.py --write", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
