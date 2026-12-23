"""Live smoke test against the MusicBrainz web service (no-key path).

Respects the descriptive User-Agent and the one-request-per-second rate limit
(the default throttle). A network error or a block skips a test; every other
error fails it. Run explicitly with::

    pytest tests/test_live.py -m live
"""
import pytest
import requests

import pymusicbrainz

pytestmark = pytest.mark.live

# A test skips when the service cannot be reached or refuses the client. Anything
# else, a changed reply included, fails it.
NETWORK_ERRORS = (requests.ConnectionError, requests.Timeout)
HTTP_ERRORS = (requests.HTTPError,)
try:  # the curl_cffi transport raises its own classes
    from curl_cffi.requests import exceptions as curl_errors
    NETWORK_ERRORS += (curl_errors.ConnectionError, curl_errors.Timeout)
    HTTP_ERRORS += (curl_errors.HTTPError,)
except ImportError:
    pass
BLOCK_STATUSES = (403, 429, 503)


def _call(function, *args, **kwargs):
    try:
        return function(*args, **kwargs)
    except NETWORK_ERRORS as error:
        pytest.skip(f"network unavailable: {error}")
    except HTTP_ERRORS as error:
        if error.response.status_code not in BLOCK_STATUSES:
            raise
        pytest.skip(f"blocked: {error}")


NIRVANA = "5b11f4ce-a62d-471e-81fc-a69a8278c7da"


def test_live_lookup_artist():
    art = _call(pymusicbrainz.get_artist, NIRVANA)
    assert art.mbid == NIRVANA
    assert art.name == "Nirvana"


def test_live_search_artist():
    res = _call(pymusicbrainz.search, "artist", "nirvana", limit=3)
    assert len(res), "search returned no hits"
    assert res.entities[0].mbid
