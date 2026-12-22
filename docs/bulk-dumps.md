# Bulk dumps

<!-- agent-hint
covers: snapshots, download, the cache, streaming rows and their errors
source: pymusicbrainz/bulk.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: dataset.md
-->

The full export is at `https://data.metabrainz.org/pub/musicbrainz/data/fullexport/`.
`mbdump.tar.bz2` holds the tables `artist`, `release`, `recording`,
`release_group`, `label` and `work`. It is several gigabytes. The library reads it
row by row and does not load a table into memory. A table that is deep in the
archive takes a long read, because the data before it is read first.

## Read typed rows

The commands below download data.

```py
import pymusicbrainz as mb

for artist in mb.stream_artists(limit=1000):
    print(artist.mbid, artist.name, artist.begin_date)
```

The typed streams are `stream_artists`, `stream_releases`, `stream_recordings`,
`stream_labels`, `stream_release_groups` and `stream_works`. `stream_rows(table)`
yields dictionaries with the column names of `bulk.COLUMNS`.

A typed row holds less than a web-service entity:

| Stream | Fields that can have a value |
| :--- | :--- |
| `stream_artists` | `mbid`, `name`, `sort_name`, `begin_date`, `end_date` |
| `stream_labels` | `mbid`, `name`, `label_code` |
| `stream_recordings` | `mbid`, `title`, `length_ms` |
| `stream_releases` | `mbid`, `title`, `barcode` |
| `stream_release_groups`, `stream_works` | `mbid`, `title` |

A label table has no sort name, so `sort_name` is `None` for a label from a dump.

## Source of the rows

| Argument | Source |
| :--- | :--- |
| `url=` | The archive over HTTP, with no copy on disk. It uses `requests`, or your session from `set_session` |
| `path=` | A local `.tar.bz2` file |
| Neither | The cached archive of `snapshot=`, downloaded when it is not there |

Without `snapshot=`, the library asks the server for the latest snapshot, also
when an archive is in the cache. Give `snapshot=` to work from the cache alone.
`download_if_missing=False` raises `FileNotFoundError` in place of a download.

## Download and cache

```py
snapshot = mb.latest_snapshot()
path = mb.download(snapshot)
```

The cache is `~/.cache/pymusicbrainz`, or `PYMUSICBRAINZ_CACHE_DIR`. `download`
keeps a file that is there, and `force=True` fetches it again. It keeps a file
only when the archive is complete: a cut or wrong download raises `ValueError`
or `requests.exceptions.ChunkedEncodingError` and leaves no file.

## Errors

A row with another number of columns than `bulk.COLUMNS` raises `ValueError`.
This means that the schema of the dump changed. No value is read under a wrong
column name. A cut archive from `url=` raises an error, such as `EOFError`. Rows
before the cut can already be yielded.

---

[← Prev](webservice.md) · [Home](index.md) · [Next →](dataset.md)
