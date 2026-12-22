"""The transport against a local server: dumps stream, and an answer from the
Internet Archive says that it is one."""
import http.server
import json
import logging
import pathlib
import threading

import pytest
import unblock_requests.session
from unblock_requests import CloudflareSession

import pymusicbrainz
from pymusicbrainz import bulk, dataset, entity, transport

ARCHIVE = (pathlib.Path(__file__).parent / "fixtures" / "mbdump.sample.tar.bz2").read_bytes()


STAMP = "20240307081530"
ARTIST = {"id": "old-id", "name": "Old Name"}
CHALLENGE = (b"<html><head><title>Just a moment...</title></head>"
             b"<body><script>window._cf_chl_opt={}</script></body></html>")


class _Handler(http.server.BaseHTTPRequestHandler):
    copy = None  # body of the archive snapshot, None for no snapshot
    asked = []

    def send(self, status, kind, body):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/wayback/available"):
            self.asked.append(self.path)
            closest = {"available": True, "timestamp": STAMP,
                       "url": f"http://{self.headers['Host']}/web/{STAMP}/x"}
            found = {} if self.copy is None else {"closest": closest}
            return self.send(200, "application/json",
                             json.dumps({"archived_snapshots": found}).encode())
        if self.path.startswith("/cut/"):  # no length, and the connection closes early
            self.send_response(200)
            self.end_headers()
            self.wfile.write(ARCHIVE[:int(self.path.split("/")[2])])
            return
        if self.path.startswith("/web/"):
            return self.send(200, "application/json", self.copy)
        if "/missing" in self.path:
            return self.send(404, "application/json", b'{"error": "Not Found"}')
        if "/live" in self.path:
            return self.send(200, "application/json", b'{"id": "new-id"}')
        down = self.path.startswith("/ws/")
        status = 403 if "challenge" in self.path else 503
        body = ARCHIVE
        if down:
            body = (CHALLENGE if status == 403 else b"<html><title>503</title>down</html>")
        self.send(status if down else 200,
                  "text/html" if down else "application/octet-stream", body)

    def log_message(self, *args):
        pass


@pytest.fixture
def server(monkeypatch):
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    for name in ("TRANSPORT", "FLARESOLVERR_URL", "BROWSERLESS_URL", "PROXY_ON_429",
                 "WAYBACK_FALLBACK"):
        monkeypatch.delenv(f"PYMUSICBRAINZ_{name}", raising=False)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    monkeypatch.setattr(unblock_requests.session, "_WAYBACK_AVAILABLE_API",
                        f"{base}/wayback/available")
    monkeypatch.setattr(transport, "WS_BASE", f"{base}/ws/2")
    monkeypatch.setattr(_Handler, "copy", json.dumps(ARTIST).encode())
    monkeypatch.setattr(_Handler, "asked", [])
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


@pytest.fixture(params=["503", "challenge", "no connection"])
def failing(request, server, monkeypatch):
    """An artist id whose live request fails."""
    if request.param == "no connection":
        monkeypatch.setattr(transport, "WS_BASE", "http://127.0.0.1:9/ws/2")
    return request.param.split()[0]


def test_a_failed_request_is_answered_by_a_marked_archive_copy(failing, caplog):
    with caplog.at_level(logging.WARNING, "pymusicbrainz"):
        artist = entity.get_artist(failing)
    assert artist.name == "Old Name"
    assert artist.archived_at == "2024-03-07T08:15:30Z"
    assert f"/web/{STAMP}id_/" in artist.archive_url
    assert artist.to_dict()["archived_at"] == "2024-03-07T08:15:30Z"
    assert "Internet Archive" in caplog.text and "2024-03-07T08:15:30Z" in caplog.text


def test_a_result_page_and_its_entities_are_marked(server, monkeypatch):
    monkeypatch.setattr(_Handler, "copy",
                        json.dumps({"artists": [ARTIST], "count": 1, "offset": 0}).encode())
    page = entity.search("artist", "x")
    assert page.archived_at == page.entities[0].archived_at == "2024-03-07T08:15:30Z"
    assert page.to_dict()["archived_at"] == "2024-03-07T08:15:30Z"


def test_a_live_answer_is_not_marked_and_does_not_ask_the_archive(server):
    artist = entity.get_artist("live")
    assert artist.mbid == "new-id"
    assert artist.archived_at is None and "archived_at" not in artist.to_dict()
    assert _Handler.asked == []


def test_not_found_is_an_answer_not_a_failure(server):
    with pytest.raises(Exception, match="404"):
        entity.get_artist("missing")
    assert _Handler.asked == []


@pytest.mark.parametrize("how", ["call", "env"])
def test_the_fallback_can_be_switched_off(server, monkeypatch, how):
    if how == "env":
        monkeypatch.setenv("PYMUSICBRAINZ_WAYBACK_FALLBACK", "0")
    else:
        monkeypatch.setattr(transport, "_wayback", None)
        pymusicbrainz.set_wayback_fallback(False)
    with pytest.raises(Exception, match="503"):
        entity.get_artist("503")
    assert _Handler.asked == []


@pytest.mark.parametrize("copy", [None, b"<html>no</html>", b'{"error": "down"}', b"{}", b"[]",
                                  b'{"message": "Rate limit"}'],
                         ids=["no snapshot", "not json", "error reply", "empty", "list", "message"])
def test_the_original_error_is_raised_when_the_archive_fails_too(server, monkeypatch, copy):
    monkeypatch.setattr(_Handler, "copy", copy)
    with pytest.raises(Exception, match="503 Server Error.*ws/2/artist/503"):
        entity.get_artist("503")
    assert _Handler.asked


def test_the_wayback_transport_mode_marks_its_answers(server, monkeypatch):
    monkeypatch.setenv("PYMUSICBRAINZ_TRANSPORT", "wayback")
    assert entity.get_artist("live").archived_at == "2024-03-07T08:15:30Z"


@pytest.mark.parametrize("copy", [b"{}", b'{"message": "x"}', b'{"artists": [], "count": 1}'],
                         ids=["empty", "message", "no offset"])
def test_an_archive_copy_that_is_no_result_page_raises_the_original_error(server, monkeypatch, copy):
    monkeypatch.setattr(_Handler, "copy", copy)
    monkeypatch.setattr(transport, "WS_BASE", "http://127.0.0.1:9/ws/2")
    with pytest.raises(Exception, match="127.0.0.1.*9") as error:
        entity.search("artist", "x")
    assert not isinstance(error.value, ValueError)


def test_exported_rows_say_that_they_are_archive_copies(server, monkeypatch, tmp_path):
    page = {"artists": [ARTIST], "count": 1, "offset": 0}
    monkeypatch.setattr(_Handler, "copy", json.dumps(page).encode())
    out = tmp_path / "artists.jsonl"
    assert dataset.export_jsonl("artists", str(out), query="x") == 1
    row = json.loads(out.read_text())
    assert row["musicbrainz_source"] == "internet-archive"
    assert row["musicbrainz_archived_at"] == "2024-03-07T08:15:30Z"


def test_a_live_row_has_no_provenance_keys(server):
    row = pymusicbrainz.ids.to_extra(entity.get_artist("live"))
    assert sorted(row) == ["musicbrainz_artist_id", "musicbrainz_id", "musicbrainz_url"]


@pytest.mark.parametrize("length", [0, 2, 100, len(ARCHIVE) - 1])
def test_a_cut_download_is_not_cached(server, monkeypatch, tmp_path, length):
    monkeypatch.setattr(transport, "DUMP_BASE", f"{server}/cut/{length}")
    monkeypatch.setenv("PYMUSICBRAINZ_CACHE_DIR", str(tmp_path))
    with pytest.raises(ValueError, match="cut short|not a bzip2"):
        bulk.download("snap")
    assert list(tmp_path.iterdir()) == []


def test_a_whole_download_without_a_length_is_cached(server, monkeypatch, tmp_path):
    monkeypatch.setattr(transport, "DUMP_BASE", f"{server}/cut/{len(ARCHIVE)}")
    monkeypatch.setenv("PYMUSICBRAINZ_CACHE_DIR", str(tmp_path))
    assert bulk.download("snap").read_bytes() == ARCHIVE
    assert [p.name for p in tmp_path.iterdir()] == [f"snap-{bulk.CORE_ARCHIVE}"]
