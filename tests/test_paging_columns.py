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
