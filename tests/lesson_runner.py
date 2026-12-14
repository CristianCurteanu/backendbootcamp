#!/usr/bin/env python3
"""Run the Python examples in lesson Markdown and write their real output back.

Fence attributes (Hugo-style, after the language):
  {output=auto}   run the block, insert/refresh a following ```text {filename="Output"} block
  {check=true}    run the block, fail on error, but show nothing
  {expect=error}  the block must raise; the last traceback line is shown as output
{cjs=true}      (js only) run as CommonJS instead of an ES module
{cont=true}     the fence continues the previous fence: a chain of fences is joined and run as ONE program at the last fragment
  Languages: python, bash, js (Node ES module), ts (Node type stripping, .mts), go (single-file program, see below)
{vet=false}     (go only) skip `go vet`, which otherwise runs before every go example
{race=true}     (go only) run with the race detector (`go run -race` / `go test -race`)
{gotest=true}   (go only) the block holds tests: run `go test -v`, show the PASS/FAIL lines without timings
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

FENCE = re.compile(r"^```(?P<lang>python|bash|js|ts|go)(?P<attrs>[^\n]*)\n(?P<code>.*?)^```[ \t]*\n", re.S | re.M)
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


class Joined:
    """A fence whose code is the concatenation of a {cont=true} chain, positioned at its last fragment."""

    def __init__(self, last, code: str) -> None:
        self.last, self.code = last, code

    def __getitem__(self, key: str) -> str:
        return self.code if key == "code" else self.last[key]

    def start(self) -> int:
        return self.last.start()


def attrs_of(raw: str) -> dict[str, str]:
    return {k: v.strip('"') for k, v in re.findall(r'(\w+)=("[^"]*"|[^\s}]+)', raw)}


NODE = shutil.which("node") or "node"
SUFFIX = {"python": ".py", "js": ".mjs", "ts": ".mts"}


GO = shutil.which("go") or "go"


def go_env(tmp: str) -> dict[str, str]:
    real = os.environ
    return {"PATH": os.path.dirname(GO) + ":/usr/local/bin:/usr/bin:/bin", "HOME": tmp, "NO_COLOR": "1", "LC_ALL": "C.UTF-8",
            "GOCACHE": real.get("GOCACHE") or str(Path.home() / ".cache" / "go-build"), "GOPATH": real.get("GOPATH") or str(Path.home() / "go"),
            "GOFLAGS": "-mod=mod", "GOTOOLCHAIN": "local", "GOPROXY": "off", "GOENV": "off", "CGO_ENABLED": "1", "GOMAXPROCS": real.get("GOMAXPROCS", "4")}


def run_go(code: str, expect_error: bool, attrs: dict[str, str]) -> tuple[bool, str]:
    """Run a single-file Go example inside a throwaway module (go 1.23)."""
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "go.mod").write_text("module lesson\n\ngo 1.23\n", encoding="utf-8")
        is_test = attrs.get("gotest") == "true"
        (d / ("lesson_test.go" if is_test else "main.go")).write_text(code, encoding="utf-8")
        env = go_env(tmp)
        race = ["-race"] if attrs.get("race") == "true" else []
        try:
            if attrs.get("vet") != "false" and not expect_error:
                v = subprocess.run([GO, "vet", "./..."], cwd=tmp, capture_output=True, text=True, timeout=120, env=env)
                if v.returncode != 0:
                    return False, "go vet: " + (v.stdout + v.stderr).strip()
            cmd = [GO, "test", "-v", "-count=1", *race, "./..."] if is_test else [GO, "run", *race, "main.go"]
            p = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=120, env=env)
        except subprocess.TimeoutExpired:
            return False, "TIMEOUT"
    if is_test:
        lines = [re.sub(r" \(\d+\.\d+s\)", "", l) for l in p.stdout.splitlines()]
        lines = [l for l in lines if re.match(r"^\s*(---|ok|FAIL|PASS|panic)", l) or l.startswith("    ")]
        lines = [re.sub(r"^ok\s+(\S+)\s+\S+.*$", r"ok  \t\1", l) for l in lines if l != "PASS"]
        text = "\n".join(lines)
        if expect_error:  # a test that must fail: show the failure report
            return p.returncode != 0, "\n".join(l for l in text.splitlines() if not l.startswith("FAIL"))
        return p.returncode == 0, text if p.returncode == 0 else (p.stdout + p.stderr).strip()
    if expect_error:
        err = [l for l in p.stderr.splitlines() if re.match(r"^(panic:|fatal error:|WARNING: DATA RACE|\./main\.go:\d+:\d+:)", l)]
        shown = p.stdout + ("\n".join(err[:3]))
        return p.returncode != 0 and bool(err), shown.rstrip("\n")
    if p.returncode != 0:
        return False, (p.stdout + p.stderr).rstrip("\n")
    return True, p.stdout.rstrip("\n")


def run(code: str, expect_error: bool, lang: str = "python", cjs: bool = False, attrs: dict[str, str] | None = None) -> tuple[bool, str]:
    if lang == "go":
        return run_go(code, expect_error, attrs or {})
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
            p = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True, timeout=(90 if lang == "bash" else 20), env={"PYTHONHASHSEED": "0", "PYTHONIOENCODING": "utf-8", "PATH": os.path.dirname(NODE) + ":" + os.path.dirname(GO) + ":/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin", "NO_COLOR": "1", "HOME": tmp, "LC_ALL": "C.UTF-8", "TERM": "dumb", **{k: v for k, v in go_env(tmp).items() if k.startswith("GO")}})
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
    matches = list(FENCE.finditer(text))
    # Fragments marked {cont=true} continue the previous fence: the chain runs as ONE program at its last fragment.
    chain_attrs: dict[int, dict[str, str]] = {}
    chain_code: dict[int, str] = {}
    interior: set[int] = set()
    for i, m in enumerate(matches):
        if attrs_of(m["attrs"]).get("cont") == "true" and i > 0:
            head = chain_attrs.get(i - 1) or attrs_of(matches[i - 1]["attrs"])
            chain_attrs[i] = head
            chain_code[i] = chain_code.get(i - 1, matches[i - 1]["code"]) + m["code"]
            interior.add(i - 1)
    for i, m in enumerate(matches):
        a = attrs_of(m["attrs"])
        pieces.append(text[pos : m.end()])
        pos = m.end()
        if i in interior:
            continue  # the chain is checked at its last fragment
        if i in chain_attrs:
            a = chain_attrs[i]
            m = Joined(m, chain_code[i])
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
                elif m["lang"] == "go":
                    with tempfile.TemporaryDirectory() as tmp:
                        (Path(tmp) / "go.mod").write_text("module lesson\n\ngo 1.23\n", encoding="utf-8")
                        (Path(tmp) / ("lesson_test.go" if a.get("gotest") == "true" else "main.go")).write_text(m["code"], encoding="utf-8")
                        check = subprocess.run([GO, "vet", "./..."], cwd=tmp, capture_output=True, text=True, timeout=120, env=go_env(tmp))
                    if check.returncode != 0:
                        raise SyntaxError((check.stdout + check.stderr).strip().splitlines()[-1])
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
        ok, out = run(m["code"], a.get("expect") == "error", m["lang"], a.get("cjs") == "true", a)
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
