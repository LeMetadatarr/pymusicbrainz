# IDs

<!-- agent-hint
covers: MBIDs and the flat identifier dictionaries
source: pymusicbrainz/ids.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: dataset.md
-->

```python
import pymusicbrainz as mb

print(mb.canonical_mbid("https://musicbrainz.org/artist/5b11f4ce-a62d-471e-81fc-a69a8278c7da"))
artist = mb.get_artist("5b11f4ce-a62d-471e-81fc-a69a8278c7da")
print(mb.to_extra(artist)["musicbrainz_artist_id"])
```

```text
5b11f4ce-a62d-471e-81fc-a69a8278c7da
5b11f4ce-a62d-471e-81fc-a69a8278c7da
```

`canonical_mbid` takes a model, an MBID or a text that holds one, and returns
`None` when there is none.

`to_extra(model)` returns a dictionary of strings. `artist_to_extra`,
`release_to_extra`, `recording_to_extra`, `release_group_to_extra`,
`label_to_extra` and `work_to_extra` do the same for one type.

| Key | Content |
| :--- | :--- |
| `musicbrainz_id` | The MBID |
| `musicbrainz_<entity>_id` | The MBID, under the name of its type |
| `musicbrainz_url` | The page of the entity |
| Other `musicbrainz_` keys | The values that the model has |

Lists, such as ISRC, ISWC and artist credits, are JSON arrays in a string.

---

[← Prev](models.md) · [Home](index.md)
