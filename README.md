# pymusicbrainz

pymusicbrainz reads [MusicBrainz](https://musicbrainz.org) metadata in two ways:
the web service (lookup, search and browse) and the full data dumps. Both need no
key. Each entity has an MBID, the MusicBrainz identifier.

You are responsible for the terms of [MusicBrainz](https://musicbrainz.org). The
core data is CC0, and the derived data is CC BY-NC-SA. See
[PROVENANCE.md](PROVENANCE.md).

## Install

Install from a clone. The PyPI package `pymusicbrainz` is another author's
package with the same import name. It needs Python 3.11 or later.

```bash
git clone https://github.com/LeMetadatarr/pymusicbrainz
cd pymusicbrainz
uv venv .venv
uv pip install --python .venv/bin/python --prerelease=allow -e .
```

The `stealth` extra installs `curl-cffi`, with which the client imitates the TLS
of a browser. It changes the exception classes of network errors. See
[Web service](docs/webservice.md#errors).

```bash
uv pip install --python .venv/bin/python --prerelease=allow -e ".[stealth]"
```

## Quickstart

```python
import pymusicbrainz as mb

mb.set_user_agent("myapp/1.0 ( me@example.com )")
artist = mb.get_artist("5b11f4ce-a62d-471e-81fc-a69a8278c7da")
print(artist.name, artist.type, artist.country)
```

```text
Nirvana Group US
```

Set your own `User-Agent`, with a contact address, as MusicBrainz asks.

## Documentation

| Page | Content |
| :--- | :--- |
| [Index](docs/index.md) | All pages |
| [Web service](docs/webservice.md) | Lookup, search, browse, errors, the archive fallback |
| [Bulk dumps](docs/bulk-dumps.md) | Read the full data dumps |
| [Datasets](docs/dataset.md) | JSON Lines export |
| [Models](docs/models.md) | The fields of each entity |
| [IDs](docs/ids.md) | MBIDs and flat identifier dictionaries |

## Licence

The code is Apache-2.0. The licence does not cover MusicBrainz data.
