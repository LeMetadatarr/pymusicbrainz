# Models

<!-- agent-hint
covers: the fields of the six entity classes and SearchResult
source: pymusicbrainz/models.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: ids.md
-->

Each class has `mbid`, `disambiguation`, `archive_url`, `archived_at`, `url` and
`to_dict()`. `to_dict()` leaves out empty values.

| Class | Other fields |
| :--- | :--- |
| `Artist` | `name`, `sort_name`, `type`, `country`, `begin_date`, `end_date`, `isnis`, `aliases` |
| `ReleaseGroup` | `title`, `primary_type`, `secondary_types`, `first_release_date`, `artist_credit` |
| `Release` | `title`, `status`, `date`, `country`, `barcode`, `release_group_mbid`, `artist_credit` |
| `Recording` | `title`, `length_ms`, `length_str`, `isrcs`, `artist_credit` |
| `Label` | `name`, `sort_name`, `type`, `country`, `label_code` |
| `Work` | `title`, `type`, `language`, `iswcs` |

`artist_credit` is a list of names. A field that the reply does not hold is `None`
or an empty list. Some fields need a sub-query, such as `inc=["isrcs"]` for a
recording. `Label.sort_name` comes from the web service only.

```python
import pymusicbrainz as mb

label = mb.search("label", "DGC", limit=2).entities[0]
print(label.to_dict()["name"], label.sort_name)
```

```text
DGC Records DGC Records
```

---

[← Prev](dataset.md) · [Home](index.md) · [Next →](ids.md)
