"""Web-service access — the no-key live path.

The MusicBrainz web service answers JSON at ``musicbrainz.org/ws/2`` with no
API key, subject to a descriptive ``User-Agent`` and a hard one-request-per-
second rate limit (both enforced by :mod:`pymusicbrainz.transport`).

Three request shapes are wrapped, each MBID-anchored:

- **lookup** — fetch one entity by MBID (``/ws/2/<entity>/<mbid>``).
- **search** — Lucene query against the search index
  (``/ws/2/<entity>?query=...``).
- **browse** — list entities linked to another entity
  (``/ws/2/<entity>?<link>=<mbid>``).

Supported entities: artist, release, recording, release-group, label, work.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, Iterator, List, Optional, Union

from pymusicbrainz import transport
from pymusicbrainz.models import (
    Artist,
    EntityType,
    Label,
    Recording,
    Release,
    ReleaseGroup,
    SearchResult,
    Work,
    model_for,
)

# The web service caps result pages at 100.
MAX_LIMIT = 100

# The JSON response key holding a search/browse list, per entity.
_LIST_KEY = {
    EntityType.ARTIST: "artists",
    EntityType.RELEASE: "releases",
    EntityType.RECORDING: "recordings",
    EntityType.RELEASE_GROUP: "release-groups",
    EntityType.LABEL: "labels",
    EntityType.WORK: "works",
}


def _coerce_type(entity: Union[str, EntityType]) -> EntityType:
    if isinstance(entity, EntityType):
        return entity
    return EntityType(entity)


def lookup(
    entity: Union[str, EntityType],
    mbid: str,
    *,
    inc: Optional[List[str]] = None,
):
    """Fetch one entity by MBID and return its typed model.

    Args:
        entity: one of the six entity types (str or :class:`EntityType`).
        mbid: the entity MBID (UUID).
        inc: optional ``inc=`` sub-queries (e.g. ``["aliases", "tags"]``).

    Returns:
        The typed model (:class:`~pymusicbrainz.models.Artist`, etc.).
    """
    etype = _coerce_type(entity)
    params: Dict[str, Any] = {}
    if inc:
        params["inc"] = "+".join(inc)
    def check(data):
        if not (isinstance(data, dict) and data.get("id")):
            raise ValueError(f"the reply holds no {etype.value}: {str(data)[:200]}")

    data = transport.get_json(f"{etype.value}/{mbid}", params, check)
    check(data)
    return _mark(model_for(etype).from_api(data), data)


def search(
    entity: Union[str, EntityType],
    query: str,
    *,
    limit: int = 25,
    offset: int = 0,
) -> SearchResult:
    """Search an entity index with a Lucene query.

    Args:
        entity: one of the six entity types.
        query: a Lucene query string (free text works too).
        limit: page size (server caps at 100).
        offset: pagination offset.

    Returns:
        A :class:`~pymusicbrainz.models.SearchResult` of typed models.
    """
    etype = _coerce_type(entity)
    if not query or not query.strip():
        return SearchResult(entity_type=etype)
    params = {
        "query": query.strip(),
        "limit": max(1, min(int(limit), MAX_LIMIT)),
        "offset": max(0, int(offset)),
    }
    data = transport.get_json(etype.value, params,
                              lambda d: _result_from_api(etype, d, params["offset"]))
    return _result_from_api(etype, data, params["offset"])


def browse(
    entity: Union[str, EntityType],
    *,
    limit: int = 25,
    offset: int = 0,
    **links: str,
) -> SearchResult:
    """Browse entities linked to another entity.

    Pass exactly one link as a keyword, e.g.
    ``browse("release-group", artist=mbid)`` or
    ``browse("release", label=mbid)``. See the MusicBrainz API docs for the
    valid link per entity.

    Returns:
        A :class:`~pymusicbrainz.models.SearchResult` of typed models.
    """
    etype = _coerce_type(entity)
    params: Dict[str, Any] = {
        "limit": max(1, min(int(limit), MAX_LIMIT)),
        "offset": max(0, int(offset)),
    }
    for k, v in links.items():
        if v:
            params[k] = v
    data = transport.get_json(etype.value, params,
                              lambda d: _result_from_api(etype, d, params["offset"]))
    return _result_from_api(etype, data, params["offset"])


def iter_search(
    entity: Union[str, EntityType],
    query: str,
    *,
    page_size: int = 100,
    max_results: Optional[int] = None,
) -> Iterator[Any]:
    """Yield search hits across pages, one model at a time.

    Honours the rate limit (one request per page). ``max_results`` caps the
    total yielded — useful for building a dataset config without exhausting an
    open-ended query.
    """
    if max_results is not None and max_results <= 0:
        return
    etype = _coerce_type(entity)
    yield from _walk(lambda offset: search(etype, query, limit=page_size, offset=offset), max_results)


def iter_browse(
    entity: Union[str, EntityType],
    *,
    page_size: int = 100,
    max_results: Optional[int] = None,
    **links: str,
) -> Iterator[Any]:
    """Yield browse hits across pages, one model at a time."""
    if max_results is not None and max_results <= 0:
        return
    etype = _coerce_type(entity)
    yield from _walk(lambda offset: browse(etype, limit=page_size, offset=offset, **links), max_results)


def _walk(fetch: Callable[[int], SearchResult], max_results: Optional[int]) -> Iterator[Any]:
    """Yield the models of the pages that *fetch* gives, up to the count.

    An empty page before the count is asked for once more; when it is still
    empty, :class:`ValueError` is raised.
    """
    yielded = 0
    offset = 0
    while True:
        page = fetch(offset)
        if not len(page) and offset < page.count:
            # the total can shrink during a long walk: the last reply decides
            page = fetch(offset)
            if not len(page) and offset < page.count:
                raise ValueError(f"empty page: read {offset} of {page.count}")
        for ent in page:
            yield ent
            yielded += 1
            if max_results is not None and yielded >= max_results:
                return
        offset += len(page)
        if not page.has_more:
            return


# Convenience typed lookups ------------------------------------------------

def get_artist(mbid: str, **kw: Any) -> Artist:
    return lookup(EntityType.ARTIST, mbid, **kw)


def get_release(mbid: str, **kw: Any) -> Release:
    return lookup(EntityType.RELEASE, mbid, **kw)


def get_recording(mbid: str, **kw: Any) -> Recording:
    return lookup(EntityType.RECORDING, mbid, **kw)


def get_release_group(mbid: str, **kw: Any) -> ReleaseGroup:
    return lookup(EntityType.RELEASE_GROUP, mbid, **kw)


def get_label(mbid: str, **kw: Any) -> Label:
    return lookup(EntityType.LABEL, mbid, **kw)


def get_work(mbid: str, **kw: Any) -> Work:
    return lookup(EntityType.WORK, mbid, **kw)


# ---------------------------------------------------------------------------

def _result_from_api(etype: EntityType, data: dict, asked: int) -> SearchResult:
    from pymusicbrainz._clean import to_int

    if not (isinstance(data, dict) and isinstance(data.get(_LIST_KEY[etype]), list)):
        raise ValueError(f"the reply holds no {_LIST_KEY[etype]!r} list: {str(data)[:200]}")
    raw = data[_LIST_KEY[etype]]
    model = model_for(etype)
    # a browse reply names them after the entity, a search reply does not
    count = to_int(data.get(f"{etype.value}-count", data.get("count")))
    offset = to_int(data.get(f"{etype.value}-offset", data.get("offset")))
    if count is None:
        raise ValueError(f"the reply holds no count: {str(data)[:200]}")
    if offset != asked:
        raise ValueError(f"asked for offset {asked}, the reply has {offset}")
    page = SearchResult(
        entities=[_mark(model.from_api(item), data) for item in raw],
        count=count,
        offset=offset,
        entity_type=etype,
    )
    return _mark(page, data)


def _mark(obj, data):
    """Record on *obj* that *data* came from the Internet Archive."""
    if isinstance(data, transport.ArchivedReply):
        obj.archive_url, obj.archived_at = data.archive_url, data.archived_at
    return obj
