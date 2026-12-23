"""Browse paging and dump columns, against the official sources. No network.

The reply keys are those of ``JSONSerializer.pm`` of musicbrainz-server: a
browse reply names the total and the offset after the entity
(``release-group-count``), a search reply has ``count`` and ``offset``. The
column lists are those of ``admin/sql/CreateTables.sql`` of the same repository.
"""
import io
import tarfile

import pytest

from pymusicbrainz import bulk, entity, transport

PLURAL = {
    "artist": "artists", "release": "releases", "recording": "recordings",
    "release-group": "release-groups", "label": "labels", "work": "works",
}

SCHEMA = {
    "artist": "id gid name sort_name begin_date_year begin_date_month begin_date_day end_date_year "
              "end_date_month end_date_day type area gender comment edits_pending last_updated ended "
              "begin_area end_area",
    "release": "id gid name artist_credit release_group status packaging language script barcode comment "
               "edits_pending quality last_updated",
    "release_group": "id gid name artist_credit type comment edits_pending last_updated",
    "recording": "id gid name artist_credit length comment edits_pending last_updated video",
    "label": "id gid name begin_date_year begin_date_month begin_date_day end_date_year end_date_month "
             "end_date_day label_code type area comment edits_pending last_updated ended",
    "work": "id gid name type comment edits_pending last_updated",
}


class _Server:
    """Five linked entities, served in pages as the web service does."""

    def __init__(self, name, total=5):
        self.headers, self.name, self.total, self.offsets = {}, name, total, []

    def get(self, url, params=None, **kwargs):
        offset, limit = params["offset"], params["limit"]
        self.offsets.append(offset)
        page = [{"id": f"mbid-{i}"} for i in range(offset, min(offset + limit, self.total))]
        body = {PLURAL[self.name]: page, f"{self.name}-offset": offset, f"{self.name}-count": self.total}

        class Reply:
            raise_for_status = staticmethod(lambda: None)
            json = staticmethod(lambda: body)

        return Reply()


@pytest.fixture
def server():
    def install(name):
        session = _Server(name)
        transport.set_delay(0.0)
        transport.set_session(session)
        return session

    yield install
    transport.set_delay(1.1)
    transport.reset_session()


@pytest.mark.parametrize("name", PLURAL)
def test_browse_reads_the_total_and_offset(server, name):
    server(name)
    page = entity.browse(name, limit=2, offset=2, artist="a")
    assert (page.count, page.offset, page.has_more) == (5, 2, True)


@pytest.mark.parametrize("name", PLURAL)
def test_iter_browse_reads_every_page(server, name):
    session = server(name)
    found = [e.mbid for e in entity.iter_browse(name, page_size=2, artist="a")]
    assert found == [f"mbid-{i}" for i in range(5)]
    assert session.offsets == [0, 2, 4]


@pytest.mark.parametrize("table", SCHEMA)
def test_columns_follow_the_schema(table):
    assert bulk.COLUMNS[table] == SCHEMA[table].split()


def _archive(path, table, values):
    data = ("\t".join(values) + "\n").encode()
    info = tarfile.TarInfo(f"mbdump/{table}")
    info.size = len(data)
    with tarfile.open(path, "w:bz2") as tar:
        tar.addfile(info, io.BytesIO(data))
    return path


@pytest.mark.parametrize("table", SCHEMA)
def test_a_row_of_the_schema_is_read_column_by_column(tmp_path, table):
    names = SCHEMA[table].split()
    path = _archive(tmp_path / "d.tar.bz2", table, [f"v-{n}" for n in names])
    assert list(bulk.stream_rows(table, path=path)) == [{n: f"v-{n}" for n in names}]


def test_a_label_row_gives_its_date_and_code(tmp_path):
    row = ["30", "gid-30", "DGC", "1990", "\\N", "\\N", "\\N", "\\N", "\\N", "7003", "4", "222",
           "", "0", "2010-01-01", "f"]
    label, = bulk.stream_labels(path=_archive(tmp_path / "d.tar.bz2", "label", row))
    assert (label.name, label.label_code, label.sort_name) == ("DGC", 7003, None)


@pytest.mark.parametrize("table", SCHEMA)
@pytest.mark.parametrize("change", [-1, 1], ids=["short", "long"])
def test_a_row_with_another_number_of_columns_raises(tmp_path, table, change):
    path = _archive(tmp_path / "d.tar.bz2", table, ["x"] * (len(SCHEMA[table].split()) + change))
    with pytest.raises(ValueError, match="columns"):
        list(bulk.stream_rows(table, path=path))


def _answer(body):
    class Session:
        headers = {}

        def get(self, url, params=None, **kwargs):
            class Reply:
                raise_for_status = staticmethod(lambda: None)
                json = staticmethod(lambda: body)

            return Reply()

    transport.set_delay(0.0)
    transport.set_session(Session())


@pytest.mark.parametrize("body", [{}, {"error": "Invalid mbid."}, []], ids=["empty", "error", "list"])
@pytest.mark.parametrize("call", [
    lambda: entity.search("artist", "x"),
    lambda: entity.browse("release-group", artist="a"),
    lambda: entity.get_artist("a"),
], ids=["search", "browse", "lookup"])
def test_a_reply_without_the_asked_data_raises(server, call, body):
    _answer(body)
    with pytest.raises(ValueError):
        call()


def test_a_reply_with_no_result_is_empty(server):
    _answer({"count": 0, "offset": 0, "artists": []})
    assert len(entity.search("artist", "x")) == 0


def test_an_archive_without_the_table_raises(tmp_path):
    path = _archive(tmp_path / "d.tar.bz2", "artist", ["x"] * 19)
    with pytest.raises(ValueError, match="mbdump/label"):
        list(bulk.stream_rows("label", path=path))


@pytest.mark.parametrize("body", [b"<html>maintenance</html>", b""], ids=["page", "empty"])
def test_a_download_that_is_no_archive_is_not_cached(tmp_path, monkeypatch, body):
    class Session:
        headers = {}

        def get(self, url, **kwargs):
            class Reply:
                raise_for_status = staticmethod(lambda: None)
                iter_content = staticmethod(lambda chunk_size: [body])

            return Reply()

    monkeypatch.setenv("PYMUSICBRAINZ_CACHE_DIR", str(tmp_path))
    transport.set_delay(0.0)
    transport.set_session(Session())
    try:
        with pytest.raises(ValueError):
            bulk.download("20260101-000000")
    finally:
        transport.set_delay(1.1)
        transport.reset_session()
    assert list(tmp_path.iterdir()) == []


def test_a_latest_page_that_names_no_snapshot_raises(monkeypatch):
    class Reply:
        text = "<html>maintenance</html>"

    monkeypatch.setattr(transport, "get", lambda url, **kwargs: Reply())
    with pytest.raises(ValueError):
        bulk.latest_snapshot()


class _Fixed:
    """A server that sends the same body whatever it is asked."""

    def __init__(self, body):
        self.headers, self.body, self.asked = {}, body, 0

    def get(self, url, **kwargs):
        self.asked += 1
        assert self.asked < 10, "the same page is asked again and again"
        body = self.body

        class Reply:
            raise_for_status = staticmethod(lambda: None)
            json = staticmethod(lambda: body)

        return Reply()


@pytest.fixture
def fixed():
    def install(body):
        session = _Fixed(body)
        transport.set_delay(0.0)
        transport.set_session(session)
        return session

    yield install
    transport.set_delay(1.1)
    transport.reset_session()


def test_a_paged_reply_without_a_count_raises(fixed):
    fixed({"artists": [{"id": "a"}], "offset": 0})
    with pytest.raises(ValueError, match="no count"):
        list(entity.iter_search("artist", "x"))


@pytest.mark.parametrize("extra", [{"release-offset": 0}, {}], ids=["repeated", "missing"])
def test_a_reply_that_repeats_an_offset_raises(fixed, extra):
    fixed({"releases": [{"id": "a"}], "release-count": 5, **extra})
    with pytest.raises(ValueError, match="offset"):
        list(entity.iter_browse("release", page_size=1, artist="a"))


@pytest.mark.parametrize("iterate", [lambda: entity.iter_search("artist", "x", max_results=0),
                                     lambda: entity.iter_browse("artist", max_results=0, area="a")],
                         ids=["search", "browse"])
def test_max_results_zero_yields_nothing_and_asks_nothing(fixed, iterate):
    session = fixed({"artists": [{"id": "a"}], "count": 1, "offset": 0,
                     "artist-count": 1, "artist-offset": 0})
    assert list(iterate()) == []
    assert session.asked == 0


class _Replies:
    """A server that gives the listed (entries, count) replies in order."""

    def __init__(self, *replies):
        self.headers, self.replies, self.offsets = {}, list(replies), []

    def get(self, url, params=None, **kwargs):
        offset = params["offset"]
        self.offsets.append(offset)
        number, count = self.replies.pop(0)
        page = [{"id": f"mbid-{offset + i}"} for i in range(number)]
        body = {"artists": page, "count": count, "offset": offset,
                "artist-count": count, "artist-offset": offset}

        class Reply:
            raise_for_status = staticmethod(lambda: None)
            json = staticmethod(lambda: body)

        return Reply()


@pytest.fixture
def replies():
    def install(*answers):
        session = _Replies(*answers)
        transport.set_delay(0.0)
        transport.set_session(session)
        return session

    yield install
    transport.set_delay(1.1)
    transport.reset_session()


ITERATORS = {"search": lambda **kw: entity.iter_search("artist", "x", **kw),
             "browse": lambda **kw: entity.iter_browse("artist", area="a", **kw)}


@pytest.mark.parametrize("iterate", ITERATORS.values(), ids=ITERATORS)
def test_an_empty_page_before_the_count_raises(replies, iterate):
    session = replies((100, 250), (0, 250), (0, 250))
    found = []
    with pytest.raises(ValueError, match="100 of 250"):
        for ent in iterate():
            found.append(ent)
    assert len(found) == 100
    assert session.offsets == [0, 100, 100]


@pytest.mark.parametrize("iterate", ITERATORS.values(), ids=ITERATORS)
def test_the_entries_of_the_second_try_are_read(replies, iterate):
    session = replies((2, 3), (0, 3), (1, 3))
    assert [e.mbid for e in iterate(page_size=2)] == ["mbid-0", "mbid-1", "mbid-2"]
    assert session.offsets == [0, 2, 2]


@pytest.mark.parametrize("last", [[(0, 2)], [(0, 3), (0, 2)]], ids=["at once", "on the second try"])
@pytest.mark.parametrize("iterate", ITERATORS.values(), ids=ITERATORS)
def test_a_count_that_shrinks_to_what_was_read_ends_the_walk(replies, iterate, last):
    session = replies((2, 3), *last)
    assert len(list(iterate(page_size=2))) == 2
    assert not session.replies


@pytest.mark.parametrize("iterate", ITERATORS.values(), ids=ITERATORS)
def test_a_count_of_zero_and_max_results_stay(replies, iterate):
    session = replies((0, 0))
    assert list(iterate()) == []
    assert len(session.offsets) == 1
    session = replies((100, 250))
    assert len(list(iterate(max_results=100))) == 100
    assert len(session.offsets) == 1
