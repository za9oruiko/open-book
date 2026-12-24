"""The official files come from other people's servers, so nothing about them is taken for granted."""

import functools
import hashlib
import http.server
import threading

import pytest

from openbook import sources


@pytest.fixture
def official(tmp_path, monkeypatch):
    """A small web server in place of the official one. Returns its folder and a source on it."""
    folder = tmp_path / "server"
    folder.mkdir()
    monkeypatch.setattr(sources, "DATA", tmp_path / "data")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=folder)
    monkeypatch.setattr(http.server.SimpleHTTPRequestHandler, "log_message", lambda *_: None)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    (folder / "rules.pdf").write_bytes(b"the rules")
    address = f"http://127.0.0.1:{server.server_port}/rules.pdf"
    yield folder / "rules.pdf", sources.Source("rules.pdf", address, hashlib.sha256(b"the rules").hexdigest())
    server.shutdown()


def test_a_file_is_downloaded_once(official):
    remote, source = official
    assert sources.fetch(source).read_bytes() == b"the rules"
    remote.unlink()
    assert sources.fetch(source).read_bytes() == b"the rules"


def test_a_changed_file_is_refused_and_not_kept(official):
    remote, source = official
    remote.write_bytes(b"other rules")
    with pytest.raises(SystemExit, match="not the file"):
        sources.fetch(source)
    assert list(source.path.parent.iterdir()) == []


def test_a_file_that_moved_away_can_be_put_there_by_hand(official):
    remote, source = official
    remote.unlink()
    with pytest.raises(SystemExit, match="HTTP 404") as error:
        sources.fetch(source)
    assert str(source.path) in str(error.value)
    source.path.write_bytes(b"the rules")
    assert sources.fetch(source) == source.path
