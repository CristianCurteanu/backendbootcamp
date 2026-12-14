#!/usr/bin/env python3
"""Run the Python examples in lesson Markdown and write their real output back.

Fence attributes (Hugo-style, after the language):
  {output=auto}   run the block, insert/refresh a following ```text {filename="Output"} block
  {check=true}    run the block, fail on error, but show nothing
  {expect=error}  the block must raise; the last traceback line is shown as output
{cjs=true}      (js only) run as CommonJS instead of an ES module
  Languages: python, bash, js (Node ES module), ts (Node type stripping, .mts)
{tsc=ok}        (ts only, needs TSC=path/to/tsc) also type-check with --strict: must have no errors
  {tsc=error}     (ts only) the type checker must report at least one error
{norun=true}    never run (network, GUI, audio, OS-specific code), but the code must still compile
No attribute -> the block is left alone.

Usage: python3 tests/lesson_runner.py [--check] PATH...   (--check = verify only, write nothing)
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

FENCE = re.compile(r"^```(?P<lang>python|bash|js|ts)(?P<attrs>[^\n]*)\n(?P<code>.*?)^```[ \t]*\n", re.S | re.M)
OUT_FENCE = re.compile(r"\A\n*```text \{filename=\"Output\"\}\n.*?^```[ \t]*\n", re.S | re.M)


def tsc_check(code: str, expect_errors: bool) -> tuple[bool, str]:
    """Type-check a TypeScript block with `tsc --strict`. Needs TSC=/path/to/tsc (and @types/node next to it)."""
    tsc = os.environ.get("TSC")
    if not tsc:
        return True, "(skipped: set TSC to a tsc binary to type-check)"
    types = Path(tsc).parent.parent / "@types"  # .../node_modules/.bin/tsc -> .../node_modules/@types
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "lesson.mts").write_text(code, encoding="utf-8")
        cmd = [tsc, "--noEmit", "--strict", "--target", "es2022", "--module", "nodenext", "--moduleResolution", "nodenext",
               "--skipLibCheck", "--types", "node", "--typeRoots", str(types), str(Path(tmp) / "lesson.mts")]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    lines = [l for l in (p.stdout + p.stderr).splitlines() if "error TS" in l]
    clean = [l.split("): ", 1)[-1] for l in lines]
    return (bool(lines) if expect_errors else not lines), "\n".join(clean) if lines else "(no type errors)"


def attrs_of(raw: str) -> dict[str, str]:
    return {k: v.strip('"') for k, v in re.findall(r'(\w+)=("[^"]*"|[^\s}]+)', raw)}


NODE = shutil.which("node") or "node"
SUFFIX = {"python": ".py", "js": ".mjs", "ts": ".mts"}


def run(code: str, expect_error: bool, lang: str = "python", cjs: bool = False) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as tmp:
        suffix = ".cjs" if (cjs and lang == "js") else SUFFIX.get(lang, ".py")
        script = Path(tmp) / ("lesson" + suffix)
        script.write_text(code, encoding="utf-8")
        if lang == "python":
            cmd = [sys.executable, "-I", str(script)]
        elif lang in ("js", "ts"):
            cmd = [NODE, "--disable-warning=ExperimentalWarning", str(script)]
        else:
            cmd = ["bash", "--noprofile", "--norc", "-c", code]
        try:
            p = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=20, env={"PYTHONHASHSEED": "0", "PYTHONIOENCODING": "utf-8", "PATH": os.path.dirname(NODE) + ":/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin", "NO_COLOR": "1", "HOME": tmp, "LC_ALL": "C.UTF-8", "TERM": "dumb"})
        except subprocess.TimeoutExpired:
            return False, "TIMEOUT"
    out = p.stdout
    if expect_error:
        last = [l for l in p.stderr.strip().splitlines() if l.strip()]
        if lang in ("js", "ts"):  # Node prints its version last; show the line that names the error
            last = [l for l in last if re.match(r"^(\w*Error|Uncaught|Error)\b.*", l) or l.startswith("[")] or last
        return p.returncode != 0, (out + (last[-1] if last else "")).rstrip("\n")
    if p.returncode != 0:
        return False, (out + p.stderr).rstrip("\n")
    return True, out.rstrip("\n")


def process(path: Path, check_only: bool) -> list[str]:
    text = path.read_text(encoding="utf-8")
    problems: list[str] = []
    pos, pieces = 0, []
    for m in FENCE.finditer(text):
        a = attrs_of(m["attrs"])
        pieces.append(text[pos : m.end()])
        pos = m.end()
        if m["lang"] == "ts" and a.get("tsc") in ("ok", "error"):
            ok, out = tsc_check(m["code"], a.get("tsc") == "error")
            if not ok:
                problems.append(f"{path}:{text[: m.start()].count(chr(10)) + 1}: tsc expectation '{a.get('tsc')}' failed:\n    " + out.replace("\n", "\n    ")[:600])
        if a.get("norun") == "true":
            try:
                if m["lang"] == "bash":
                    check = subprocess.run(["bash", "-n"], input=m["code"], capture_output=True, text=True, timeout=10)
                    if check.returncode != 0:
                        raise SyntaxError(check.stderr.strip().splitlines()[-1] if check.stderr else "bash syntax error")
                elif m["lang"] in ("js", "ts"):
                    source = m["code"]
                    if m["lang"] == "ts":  # node --check does not strip types, so strip them first
                        strip = subprocess.run([NODE, "-e", "process.stdout.write(require('node:module').stripTypeScriptTypes(process.env.SRC))"],
                                               env={**os.environ, "SRC": source}, capture_output=True, text=True, timeout=20)
                        if strip.returncode != 0:
                            raise SyntaxError(next((l for l in strip.stderr.splitlines() if "Error" in l), "type stripping failed"))
                        source = strip.stdout
                    with tempfile.TemporaryDirectory() as tmp:
                        f = Path(tmp) / ("c" + (".cjs" if a.get("cjs") == "true" and m["lang"] == "js" else SUFFIX[m["lang"]]))
                        f.write_text(source, encoding="utf-8")
                        check = subprocess.run([NODE, "--check", str(f)], capture_output=True, text=True, timeout=20)
                    if check.returncode != 0:
                        raise SyntaxError(next((l for l in check.stderr.splitlines() if "Error" in l), "syntax error"))
                else:
                    compile(m["code"], "<lesson>", "exec")
            except SyntaxError as error:
                line = text[: m.start()].count("\n") + 1 + (error.lineno or 0)
                problems.append(f"{path}:{line}: syntax error in norun example: {error.msg}")
            continue
        if not (a.get("output") == "auto" or a.get("check") == "true" or a.get("expect") == "error"):
            continue
        ok, out = run(m["code"], a.get("expect") == "error", m["lang"], a.get("cjs") == "true")
        if not ok:
            line = text[: m.start()].count("\n") + 1
            problems.append(f"{path}:{line}: example failed:\n    " + out.replace("\n", "\n    ")[:600])
            continue
        if a.get("check") == "true" or check_only:
            continue
        rest = text[pos:]
        old = OUT_FENCE.match(rest)
        if old:
            pos += old.end()
        shown = out if out else "(no output)"
        pieces.append(f'\n```text {{filename="Output"}}\n{shown}\n```\n')
    pieces.append(text[pos:])
    new = "".join(pieces)
    if not check_only and new != text:
        path.write_text(new, encoding="utf-8")
    return problems


def main(argv: list[str]) -> int:
    check_only = "--check" in argv
    paths = [Path(a) for a in argv if not a.startswith("--")]
    files = [f for p in paths for f in ([p] if p.is_file() else sorted(p.rglob("*.md")))]
    bad: list[str] = []
    for f in files:
        bad += process(f, check_only)
    for b in bad:
        print(b)
    print(f"{len(files)} files, {len(bad)} problems")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
