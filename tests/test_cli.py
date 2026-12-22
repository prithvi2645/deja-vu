"""The terminal client against a real engine running in a background thread."""
import socket
import sys
import threading
import time

import pytest
import uvicorn

import dejavu_cli
from dejavu import main


@pytest.fixture
def engine(monkeypatch):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=port, log_level="error"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    monkeypatch.setattr(dejavu_cli, "URL", f"http://127.0.0.1:{port}")
    yield
    server.should_exit = True
    t.join(timeout=5)


def test_capture_then_watch_surfaces_the_fix(engine, capsys):
    assert dejavu_cli.main(["capture", "--error", "python asyncio gather: aiohttp ClientSession is closed after shutdown",
                            "--fix", "keep the session open until gather finishes"]) == 0
    assert "remembered" in capsys.readouterr().out

    failing = [sys.executable, "-c",
               "import sys; print('javascript Promise.all rejects after the socket is closed at shutdown', file=sys.stderr); sys.exit(3)"]
    code = dejavu_cli.main(["watch", "--", *failing])
    err = capsys.readouterr().err
    assert code == 3, "watch must pass the wrapped command's exit code through"
    assert "you've been here before" in err and "keep the session open" in err


def test_watch_is_quiet_when_the_command_succeeds(engine, capsys):
    assert dejavu_cli.main(["watch", "--", sys.executable, "-c", "print('fine')"]) == 0
    assert "deja vu" not in capsys.readouterr().err


def test_watch_survives_an_unreachable_engine(monkeypatch, capsys):
    monkeypatch.setattr(dejavu_cli, "URL", "http://127.0.0.1:9")
    code = dejavu_cli.main(["watch", "--", sys.executable, "-c",
                            "import sys; print('some long enough failure text', file=sys.stderr); sys.exit(5)"])
    assert code == 5 and "not reachable" in capsys.readouterr().err


def test_watch_reports_a_missing_command(capsys):
    assert dejavu_cli.main(["watch", "--", "definitely-not-a-real-binary"]) == 127
