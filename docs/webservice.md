# Web service

<!-- agent-hint
covers: lookup, search, browse, paging, rate limit, session, errors, the Internet Archive fallback
source: pymusicbrainz/entity.py, pymusicbrainz/transport.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: models.md, bulk-dumps.md
-->

The calls read `https://musicbrainz.org/ws/2`. The entity types are `artist`,
`release`, `recording`, `release-group`, `label` and `work`, as a string or as
`EntityType`. The library only reads. It does not log in, submit data or fetch
cover art.

## Look up one entity

```python
import pymusicbrainz as mb

artist = mb.lookup("artist", "5b11f4ce-a62d-471e-81fc-a69a8278c7da")
print(artist.name, artist.begin_date, artist.end_date)
```

```text
Nirvana 1987 1994-04-05
```

`get_artist`, `get_release`, `get_recording`, `get_release_group`, `get_label`
and `get_work` do the same for one type. `inc=["aliases"]` adds sub-queries of
the web service.

## Search and browse

```python
import pymusicbrainz as mb

page = mb.search("label", "DGC", limit=2)
print([label.name for label in page], page.offset, page.has_more)
groups = mb.browse("release-group", artist="5b11f4ce-a62d-471e-81fc-a69a8278c7da", limit=2)
print([group.title for group in groups], groups.has_more)
```

```text
['DGC Records', 'DGC ENTERTAINMENT'] 0 True
['Nevermind', 'Bleach'] True
```

`search` takes a Lucene query. An empty query gives an empty result and sends no
request. `browse` takes one link as a keyword, such as `artist=`, `label=` or
`release=`. The library does not check the link: the web service does.

Both return a `SearchResult` with `count` (the total on the server), `offset`,
`has_more` and the entities. `limit` is 1 to 100, and a value outside that range
is moved into it.

## Paging

`iter_search` and `iter_browse` yield one entity at a time and send one request
for each page. They take `page_size` and `max_results`. `max_results=0` yields
nothing and sends no request.

A reply without a list or without a count raises `ValueError`. A reply with
another offset than the one asked for, such as a repeated first page, raises
`ValueError`, so a loop cannot read one page again and again.

## Rate limit, User-Agent, session, proxy and timeout

The client waits 1.1 seconds between the starts of two requests. MusicBrainz
allows one request per second, so do not call `set_delay` with a smaller value.

`set_user_agent` sets the header and starts a new session. It drops a session
from `set_session`, so call `set_user_agent` first.

`set_session(session)` uses your session for each request, downloads included.
`reset_session()` returns to the default session. For a proxy, set the
`HTTPS_PROXY` variable. Each request has a timeout of 30 seconds.

## Errors

| Case | Result |
| :--- | :--- |
| HTTP status 400 or higher | `HTTPError`, such as 404 for an unknown MBID, 503 for too many requests |
| A bot challenge page | `RuntimeError` |
| A reply that is not JSON | `ValueError` |
| A reply without the entity or the result page | `ValueError` |
| Network failure or time limit | `ConnectionError` or `Timeout` |

The classes are those of `requests`. With the `stealth` extra, only network
errors are the classes of `curl_cffi.requests.exceptions`, and HTTP errors stay
`requests.HTTPError`. An empty result page is
not an error: it means that nothing matched.

`iter_search` and `iter_browse` ask for an empty page once more when the count of
the reply is not reached. When the page is still empty, they raise `ValueError`
with how many of how many entities they read. A count that falls to the number
read ends the walk.

## Internet Archive fallback

A request that fails is answered by the latest Internet Archive copy of the same
address. It fails when no reply comes, when the reply is a bot challenge, a 403,
429 or 5xx status, or when the body is not JSON. Other 4xx statuses raise at once.
A copy without the entity or result page is not used. When there is no usable
copy, the error of the live request is raised.

A copy can be old. The model or `SearchResult` then has `archive_url` and
`archived_at`, and a warning is logged. Live data has `None` in both. Dataset rows
from a copy have `musicbrainz_source` (`internet-archive`) and
`musicbrainz_archived_at`.

```python
import pymusicbrainz as mb

mb.set_wayback_fallback(False)
artist = mb.get_artist("5b11f4ce-a62d-471e-81fc-a69a8278c7da")
print(artist.archived_at)
```

```text
None
```

`PYMUSICBRAINZ_WAYBACK_FALLBACK=0` also switches the fallback off. A session from
`set_session` has no fallback.

`PYMUSICBRAINZ_TRANSPORT=wayback` reads every
web-service reply from the archive, also when the fallback is off. With that variable,
`latest_snapshot` asks the archive too, and raises
`RuntimeError` when it has no copy. Dump downloads never come from the archive.

---

[← Prev](index.md) · [Home](index.md) · [Next →](bulk-dumps.md)
