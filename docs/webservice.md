# Web service

The MusicBrainz web service answers JSON at `https://musicbrainz.org/ws/2` with no
API key. `pymusicbrainz.entity` wraps three request shapes. Each is anchored on the
MBID and returns typed models.

The service requires a descriptive `User-Agent` and one request per second. The
client enforces both through `pymusicbrainz.transport` (`set_user_agent`,
`set_delay`, default 1.1 seconds). See [`../PROVENANCE.md`](../PROVENANCE.md).

## Entities

`artist`, `release`, `recording`, `release-group`, `label`, `work`. Pass the type as
a string or as `pymusicbrainz.EntityType`.

## Lookup: one entity by MBID

```python
import pymusicbrainz as mb

mb.lookup("artist", "5b11f4ce-a62d-471e-81fc-a69a8278c7da")
mb.get_release("<mbid>", inc=["release-groups"])   # optional inc= sub-queries
```

## Search: Lucene query

```python
res = mb.search("recording", 'recording:"Smells Like Teen Spirit"', limit=10)
print(res.count, res.offset, res.has_more)
for rec in res:
    print(rec.mbid, rec.title, rec.length_str)
```

`iter_search` pages through results automatically, one request per page,
rate-limited:

```python
for rec in mb.iter_search("recording", "nirvana", max_results=250):
    ...
```

## Browse: entities linked to another

Pass exactly one link keyword (see the MusicBrainz API docs for valid links per
entity):

```python
mb.browse("release-group", artist="<artist-mbid>")
mb.browse("release", label="<label-mbid>")
mb.browse("recording", release="<release-mbid>")
```

`iter_browse` pages the same way:

```python
for rg in mb.iter_browse("release-group", artist="<mbid>", max_results=100):
    print(rg.title)
```

## Pagination

`search` and `browse` accept `limit` (server cap 100, `mb.MAX_LIMIT`) and `offset`.
`SearchResult.count` is the server total. `has_more` tells you when to fetch the next
page.

`iter_search` and `iter_browse` ask for an empty page once more when the count of
the reply is not reached. When the page is still empty, they raise `ValueError`
with how many of how many entities they read. A count that falls to the number
read ends the walk.

## Internet Archive fallback

A request that fails is answered by the latest Internet Archive copy of the same
address. A request fails when no reply comes, when the reply is a bot challenge,
403, 429 or 5xx, or when the body is not JSON. Other 4xx replies raise at once.
A copy that holds no entity or result page is not used. When there is no usable
copy, the error of the live request is raised.

The data of a copy can be old. The model or `SearchResult` then has
`archive_url` and `archived_at`, a warning is logged, and dataset rows have
`musicbrainz_source` and `musicbrainz_archived_at`.

Switch the fallback off with `mb.set_wayback_fallback(False)` or with
`PYMUSICBRAINZ_WAYBACK_FALLBACK=0`. A session set with `mb.set_session` has no
fallback.

---
[← Quickstart](quickstart.md) · [Home](README.md) · [Bulk dumps →](bulk-dumps.md)
