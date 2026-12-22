"""The transport against a local server: dumps stream, and a failed web-service
request is an error, never an old copy from the Internet Archive."""
import http.server
import pathlib
import threading

import pytest
import unblock_requests.session
from unblock_requests import CloudflareSession

from pymusicbrainz import bulk, transport

ARCHIVE = (pathlib.Path(__file__).parent / "fixtures" / "mbdump.sample.tar.bz2").read_bytes()


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        down = self.path.startswith("/ws/")
        status = 403 if "challenge" in self.path else 503
        body = ARCHIVE
        if down:
            body = (b"<html><head><title>Just a moment...</title></head>"
                    b"<body><script>window._cf_chl_opt={}</script></body></html>"
                    if status == 403 else b"<html><title>503</title>down</html>")
        self.send_response(status if down else 200)
        self.send_header("Content-Type", "text/html" if down else "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def server(monkeypatch):
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    for name in ("TRANSPORT", "FLARESOLVERR_URL", "BROWSERLESS_URL", "PROXY_ON_429"):
        monkeypatch.delenv(f"PYMUSICBRAINZ_{name}", raising=False)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    transport.set_delay(0.0)
    transport.reset_session()
    yield base
    httpd.shutdown()
    transport.set_delay(1.1)
    transport.reset_session()


@pytest.fixture
def buffered_curl(monkeypatch):
    """The curl path of unblock-requests with the ``stealth`` extra: it drops
    ``stream`` and returns the body in memory, with ``raw`` set to ``None``."""
    def via_curl(self, method, url, **kwargs):
        return unblock_requests.session._make_response(url, content=ARCHIVE)

    monkeypatch.setattr(CloudflareSession, "_via_curl", via_curl)


def test_a_dump_streams_from_a_url_with_the_stealth_extra(server, buffered_curl):
    rows = list(bulk.stream_rows("artist", url=f"{server}/mbdump.tar.bz2"))
    assert [r["name"] for r in rows][:1] == ["Nirvana"] and len(rows) == 2


def test_a_dump_download_is_not_held_in_memory(server, buffered_curl, monkeypatch, tmp_path):
    seen = []
    real = transport.get

    def get(url, **kwargs):
        seen.append(real(url, **kwargs))
        return seen[-1]

    monkeypatch.setattr(transport, "get", get)
    monkeypatch.setattr(transport, "DUMP_BASE", server)
    monkeypatch.setenv("PYMUSICBRAINZ_CACHE_DIR", str(tmp_path))
    path = bulk.download("snap")
    assert path.read_bytes() == ARCHIVE
    assert seen[-1].raw is not None


def test_an_injected_session_serves_dumps_too(server):
    asked = []

    class Session:
        def get(self, url, **kwargs):
            asked.append(url)
            return unblock_requests.session._make_response(url, content=b"20260101-000000\n")

    transport.set_session(Session())
    transport.get("http://dumps/x", stream=True)
    assert asked == ["http://dumps/x"]


@pytest.mark.parametrize("path", ["artist/x", "artist/challenge", None],
                         ids=["503", "challenge", "no connection"])
@pytest.mark.parametrize("flag", ["", "1"], ids=["default", "env flag"])
def test_a_failed_request_is_not_answered_by_the_archive(server, monkeypatch, path, flag):
    archived = []

    def snapshot(url, **kwargs):
        archived.append(url)
        return '{"id": "old-copy"}'

    monkeypatch.setattr(unblock_requests.session, "wayback_html", snapshot)
    monkeypatch.setenv("PYMUSICBRAINZ_WAYBACK_FALLBACK", flag)
    base = server if path else "http://127.0.0.1:9"
    monkeypatch.setattr(transport, "WS_BASE", f"{base}/ws/2")
    with pytest.raises(Exception):
        transport.get_json(path or "artist/x")
    assert archived == []
