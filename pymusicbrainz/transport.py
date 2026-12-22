"""HTTP transport for MusicBrainz — the dataset backbone.

Two live data paths share one transport layer:

- the **web service** (``musicbrainz.org/ws/2``) — JSON over HTTP, no API key.
  MusicBrainz requires a *descriptive* ``User-Agent`` and enforces a hard
  **one request per second** rate limit per client. Both are honoured here: a
  ``>= 1 s`` throttle is the default, and the user agent identifies the app and
  a contact address. See <https://musicbrainz.org/doc/MusicBrainz_API>.
- the **full data dumps** (``data.metabrainz.org/.../fullexport``) — the bulk
  path; large ``.tar.bz2`` archives of PostgreSQL ``COPY`` TSV tables, streamed
  member-by-member by :mod:`pymusicbrainz.bulk`.

The session is an :class:`unblock_requests.CloudflareSession` when that package
is installed, falling back to ``curl_cffi`` and then plain ``requests``.

A web-service request that fails (no reply, a bot challenge, 403, 429, 5xx or a
body that is not JSON) is answered by the latest Internet Archive copy of the
same URL. Such an answer is an :class:`ArchivedReply` and is logged as a
warning. :func:`set_wayback_fallback` or ``PYMUSICBRAINZ_WAYBACK_FALLBACK=0``
switches this off. An injected session is never backed by the archive.

Streamed downloads (the dumps) use a plain ``requests`` session, because the
``curl_cffi`` path holds a whole body in memory.
Environment knobs use the ``PYMUSICBRAINZ`` prefix.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from datetime import datetime
from typing import Any, Callable, Dict, Optional
from urllib.parse import urlencode

from pymusicbrainz.version import __version__

WS_BASE = "https://musicbrainz.org/ws/2"
DUMP_BASE = "https://data.metabrainz.org/pub/musicbrainz/data/fullexport"

ENV_PREFIX = "PYMUSICBRAINZ"
LOG = logging.getLogger(__name__)

# MusicBrainz mandates a descriptive User-Agent identifying the application and
# a way to contact the author. Override with set_user_agent().
_user_agent = (
    f"pymusicbrainz/{__version__} ( https://github.com/LeMetadatarr/pymusicbrainz ; "
    "jarbasai@mailfence.com )"
)

_HEADERS = {
    "User-Agent": _user_agent,
    "Accept": "application/json",
}

_session: Optional[Any] = None
_injected = False
_last_request: float = 0.0
_wayback: Optional[bool] = None  # None: the environment decides
# The web service is capped at 1 req/sec; default to a polite >= 1 s throttle.
_min_delay: float = 1.1


def set_user_agent(user_agent: str) -> None:
    """Set the descriptive ``User-Agent`` MusicBrainz requires.

    Should identify your application/version and a contact (URL or email), e.g.
    ``"myapp/1.0 ( me@example.com )"``. Resets the session so the new header
    takes effect.
    """
    global _user_agent
    _user_agent = user_agent.strip() or _user_agent
    _HEADERS["User-Agent"] = _user_agent
    reset_session()


def set_delay(seconds: float) -> None:
    """Set the minimum delay between web-service requests (default 1.1 s).

    MusicBrainz enforces one request per second; do not set this below 1.0 for
    the live web service or you risk HTTP 503 rate-limit errors.
    """
    global _min_delay
    _min_delay = max(0.0, seconds)


def set_wayback_fallback(enabled: bool) -> None:
    """Let the Internet Archive answer a failed web-service request (default),
    or not. Overrides ``PYMUSICBRAINZ_WAYBACK_FALLBACK``."""
    global _wayback
    _wayback = bool(enabled)


def _wayback_enabled() -> bool:
    if _wayback is not None:
        return _wayback
    value = os.environ.get(f"{ENV_PREFIX}_WAYBACK_FALLBACK", "").strip().lower()
    return value not in ("0", "false", "no", "off")


class ArchivedReply(dict):
    """A web-service reply taken from the Internet Archive.

    Attributes:
        archive_url: the snapshot that was read.
        archived_at: the date of the snapshot, ``YYYY-MM-DDTHH:MM:SSZ`` (UTC).
    """

    def __init__(self, data: dict, archive_url: str, archived_at: str):
        super().__init__(data)
        self.archive_url = archive_url
        self.archived_at = archived_at


def _archived(url: str) -> Optional[ArchivedReply]:
    """The latest archive copy of *url*, or ``None`` if there is no usable one."""
    import requests
    from unblock_requests import wayback_html

    fetched = []

    def fetch(address: str, **kwargs: Any) -> Any:
        resp = requests.get(address, **kwargs)
        fetched.append(resp.url)
        return resp

    body = wayback_html(url, headers=_HEADERS, get=fetch)
    if body is None:
        return None
    stamp = re.search(r"/web/(\d{14})", fetched[-1])
    try:
        data = json.loads(body)
    except ValueError:
        return None
    if not stamp or not isinstance(data, dict) or "error" in data:
        return None
    when = datetime.strptime(stamp[1], "%Y%m%d%H%M%S").strftime("%Y-%m-%dT%H:%M:%SZ")
    return ArchivedReply(data, fetched[-1], when)


def _make_session() -> Any:
    try:
        from unblock_requests import CloudflareSession

        session = CloudflareSession(env_prefix=ENV_PREFIX, wayback_fallback=False)
        session.headers.update(_HEADERS)
        return session
    except ImportError:
        pass

    try:
        import curl_cffi.requests as cffi_requests  # type: ignore
        from curl_cffi import BrowserType

        supported = {e.value for e in BrowserType}
        for candidate in ("firefox120", "firefox135", "chrome124", "chrome136"):
            if candidate in supported:
                impersonate = candidate
                break
        else:
            impersonate = next(iter(supported))
        session = cffi_requests.Session(impersonate=impersonate)
        session.headers.update(_HEADERS)
        return session
    except ImportError:
        import requests

        session = requests.Session()
        session.headers.update(_HEADERS)
        return session


def get_session() -> Any:
    global _session
    if _session is None:
        _session = _make_session()
    return _session


def set_session(session: Any) -> None:
    """Inject a custom session (tests, custom transports). It serves every
    request, streamed downloads included."""
    global _session, _injected
    _session, _injected = session, True


def reset_session() -> None:
    global _session, _injected
    _session, _injected = None, False


def _throttle() -> None:
    global _last_request
    elapsed = time.time() - _last_request
    if elapsed < _min_delay:
        time.sleep(_min_delay - elapsed)
    _last_request = time.time()


def get(url: str, **kwargs: Any) -> Any:
    """Throttled GET returning the raw response object."""
    _throttle()
    kwargs.setdefault("timeout", 30)
    if kwargs.get("stream") and not _injected:
        import requests

        resp = requests.get(url, headers=_HEADERS, **kwargs)
    else:
        resp = get_session().get(url, **kwargs)
    resp.raise_for_status()
    return resp


def get_json(path: str, params: Optional[Dict[str, Any]] = None,
             check: Optional[Callable[[dict], Any]] = None) -> Any:
    """GET a web-service endpoint under ``/ws/2`` and decode the JSON body.

    Args:
        path: API path relative to ``/ws/2`` (e.g. ``"artist/<mbid>"`` or
            ``"release-group"``). An absolute URL is used verbatim.
        params: Query parameters; ``fmt=json`` is added automatically.
        check: called with an archive copy; it raises when the copy is not
            what the caller asked for, and the copy is then not used.

    Returns:
        The decoded JSON body (``dict``). It is an :class:`ArchivedReply` when
        the Internet Archive answered.

    Raises:
        Exception: the error of the live request, also when the archive was
            tried and had no usable copy.
    """
    query: Dict[str, Any] = dict(params or {})
    query.setdefault("fmt", "json")
    url = path if path.startswith("http") else f"{WS_BASE}/{path.lstrip('/')}"
    full = f"{url}{'&' if '?' in url else '?'}{urlencode(query)}"
    if not _injected and os.environ.get(f"{ENV_PREFIX}_TRANSPORT", "").lower() == "wayback":
        reply = _archived(full)
        if reply is not None and check:
            check(reply)
        if reply is None:
            raise RuntimeError(f"no Internet Archive copy of {full}")
        return reply
    try:
        return get(url, params=query).json()
    except Exception as error:
        status = getattr(getattr(error, "response", None), "status_code", None)
        answered = status is not None and 400 <= status < 500 and status not in (403, 429)
        if answered or _injected or not _wayback_enabled():
            raise
        try:
            reply = _archived(full)
            if reply is not None and check:
                check(reply)
        except Exception:
            LOG.debug("no usable Internet Archive copy", exc_info=True)
            reply = None
        if reply is None:
            raise
        LOG.warning("live request failed (%s); using the Internet Archive copy "
                    "of %s from %s", error, full, reply.archived_at)
        return reply
