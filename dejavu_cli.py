#!/usr/bin/env python3
"""Deja Vu in the terminal: the nudge arrives where the failure happens.

    python dejavu_cli.py watch -- pytest -x          run a command; if it fails, check it against your memories
    python dejavu_cli.py probe "KeyError: 'user'"    ask about a problem directly (reads stdin if no text)
    python dejavu_cli.py capture --error "..." --fix "..."   remember something you just solved

The engine must be running (uvicorn dejavu.main:app). Point at another one with DEJAVU_URL.
Standard library only, so it works in any shell without installing anything.
"""
from __future__ import annotations

import argparse
import collections
import json
import locale
import os
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request

URL = os.getenv("DEJAVU_URL", "http://127.0.0.1:8000").rstrip("/")
TAIL_LINES = 60          # how much of a failing command's output is treated as "the error"


def _post(path: str, payload: dict, timeout: float = 60.0) -> dict:
    req = urllib.request.Request(URL + path, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _ask(text: str) -> dict | None:
    """Probe the engine. Returns None (after saying why) rather than raising: a memory
    tool that breaks the command it watches is worse than no tool."""
    try:
        return _post("/probe", {"text": text})
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:200]
        print(f"[deja vu] engine error {e.code}: {detail}", file=sys.stderr)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f"[deja vu] engine not reachable at {URL} ({getattr(e, 'reason', e)})", file=sys.stderr)
    return None


def render_hits(result: dict, out=None) -> int:
    out = out or sys.stderr          # resolved at call time so redirected stderr is honoured
    hits = result.get("hits") or []
    if not hits:
        print("[deja vu] nothing in your memory matches this one.", file=out)
        return 0
    for h in hits:
        kind = "pattern" if h["kind"] == "pattern" else "memory"
        bar = "#" * round(h["confidence"] * 10) + "-" * (10 - round(h["confidence"] * 10))
        print(f"\n[deja vu] you've been here before ({kind}, confidence [{bar}] {h['confidence']:.0%})", file=out)
        print(f"  {h['title']}", file=out)
        print(f"  why:  {'; '.join(h['reasons']) or 'similar wording'}", file=out)
        if h.get("resolution"):
            print(f"  fix:  {h['resolution']}", file=out)
        for a in h.get("failed_attempts") or []:
            print(f"  not:  {a}", file=out)
    return len(hits)


def cmd_probe(args) -> int:
    text = " ".join(args.text) if args.text else sys.stdin.read()
    res = _ask(text.strip())
    if res is None:
        return 2
    if res.get("reason"):
        print(f"[deja vu] {res['reason']}", file=sys.stderr)
        return 0
    render_hits(res)
    return 0


def _tee(pipe, out, tail) -> None:
    """Show a child stream as it arrives and keep its last lines."""
    encoding = locale.getpreferredencoding(False)
    raw = getattr(out, "buffer", None)
    partial = b""
    for chunk in iter(lambda: pipe.read1(4096), b""):    # read1: prompts without a newline still show
        if raw is not None:
            out.flush()
            raw.write(chunk)
            raw.flush()
        else:
            out.write(chunk.decode(encoding, "replace"))
        *lines, partial = (partial + chunk).split(b"\n")
        tail.extend(line.decode(encoding, "replace").rstrip("\r") for line in lines)
        partial = partial[-4096:]
    if partial:
        tail.append(partial.decode(encoding, "replace"))


def cmd_watch(args) -> int:
    cmd = args.command[1:] if args.command and args.command[0] == "--" else args.command
    if not cmd:
        print("usage: dejavu_cli.py watch -- <command> [args...]", file=sys.stderr)
        return 2
    # which() applies PATHEXT, so npm, npx and other .cmd launchers work on Windows
    exe = shutil.which(cmd[0]) or cmd[0]
    try:
        proc = subprocess.Popen([exe, *cmd[1:]], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except FileNotFoundError:
        print(f"[deja vu] command not found: {cmd[0]}", file=sys.stderr)
        return 127
    tail: collections.deque[str] = collections.deque(maxlen=TAIL_LINES)
    # both streams: pytest and many other tools report failures on stdout
    out_reader = threading.Thread(target=_tee, args=(proc.stdout, sys.stdout, tail))
    out_reader.start()
    _tee(proc.stderr, sys.stderr, tail)
    out_reader.join()
    code = proc.wait()
    if code != 0:
        text = "\n".join(tail).strip()
        if len(text) >= 12:
            res = _ask(text)
            if res is not None and not res.get("reason"):
                render_hits(res)
    return code


def cmd_capture(args) -> int:
    body = {"error_text": args.error or "", "context": args.context or "",
            "resolution": args.fix or "", "failed_attempts": args.tried or []}
    try:
        res = _post("/memories", body)
    except urllib.error.HTTPError as e:      # before URLError, which is its parent class
        print(f"[deja vu] engine error {e.code}: {e.read().decode(errors='replace')[:200]}", file=sys.stderr)
        return 2
    except (urllib.error.URLError, OSError) as e:
        print(f"[deja vu] engine not reachable at {URL} ({getattr(e, 'reason', e)})", file=sys.stderr)
        return 2
    if res.get("kept"):
        print(f"[deja vu] remembered: {res['memory']['title']}")
        for p in res.get("consolidated", []):
            print(f"[deja vu] pattern noticed: {p['title']}")
    else:
        print(f"[deja vu] not kept: {res.get('reason')}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="dejavu", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("probe", help="check a problem against your memories")
    p.add_argument("text", nargs="*")
    p.set_defaults(fn=cmd_probe)
    w = sub.add_parser("watch", help="run a command and check its error if it fails")
    w.add_argument("command", nargs=argparse.REMAINDER)
    w.set_defaults(fn=cmd_watch)
    c = sub.add_parser("capture", help="remember a mistake you just solved")
    c.add_argument("--error", help="the error text")
    c.add_argument("--context", help="what you were doing")
    c.add_argument("--fix", help="what fixed it")
    c.add_argument("--tried", action="append", help="something that did NOT work (repeatable)")
    c.set_defaults(fn=cmd_capture)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
