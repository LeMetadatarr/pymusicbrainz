---
name: pymusicbrainz
description: Read MusicBrainz artists, releases, recordings, labels and works with a Python client that needs no key. Use it to answer a question about music metadata.
---
# pymusicbrainz

## When to use

Use this skill for a question about an artist, album, track, label or
composition, such as "What country is Portishead from?" or "List the albums by
Massive Attack."

## Install

Install from a clone. The PyPI package `pymusicbrainz` is another author's
package. It needs Python 3.11 or later.

```bash
git clone https://github.com/LeMetadatarr/pymusicbrainz
cd pymusicbrainz
uv venv .venv
uv pip install --python .venv/bin/python --prerelease=allow -e .
```

## Calls

```python
import pymusicbrainz as mb

artist = mb.get_artist("5b11f4ce-a62d-471e-81fc-a69a8278c7da")
print(artist.name, artist.country, artist.url)
```

```text
Nirvana US https://musicbrainz.org/artist/5b11f4ce-a62d-471e-81fc-a69a8278c7da
```

| Need | Call |
| :--- | :--- |
| Find by name | `mb.search("artist", "Portishead")` |
| One entity by MBID | `get_artist`, `get_release`, `get_recording`, `get_release_group`, `get_label`, `get_work` |
| Albums of an artist | `mb.browse("release-group", artist=mbid)` |
| All results | `mb.iter_search(...)`, `mb.iter_browse(...)` |
| Millions of records | `mb.stream_artists()` and the other [dump streams](docs/bulk-dumps.md) |

The fields of each entity are in [docs/models.md](docs/models.md). The errors are
in [docs/webservice.md](docs/webservice.md#errors).

The client sends one request each 1.1 seconds. Set your own `User-Agent` with
`set_user_agent`.

## Answers to the user

An empty result means that nothing matched. An error is not an empty result: say
that the data could not be read. When a result has `archived_at`, it is an
Internet Archive copy from that date, so say that it can be old.

For an artist, give the name, country, type and active years. For an album, give
the title, type, year and artists. For a track, give the title, artist and
`length_str`. For the year of an album, use `ReleaseGroup.first_release_date`,
not the date of one release.
