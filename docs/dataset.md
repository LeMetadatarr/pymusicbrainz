# Datasets

<!-- agent-hint
covers: dataset configs, rows, export to JSON Lines
source: pymusicbrainz/dataset.py, pymusicbrainz/ids.py
generated: no
verify: python ../.github/scripts/check_examples.py
see: ids.md
-->

`pymusicbrainz.dataset` writes entities as flat rows. The configs are `artists`,
`releases`, `recordings`, `labels`, `release_groups` and `works`. Each row has
`musicbrainz_id`. The fields are those of [IDs](ids.md).

```python
from pymusicbrainz import dataset

print(dataset.export_jsonl("labels", "labels.jsonl", query="DGC", limit=2))
for row in dataset.rows("labels", query="DGC", limit=1):
    print(row["musicbrainz_name"], row["musicbrainz_sort_name"])
```

```text
2
DGC Records DGC Records
```

| Argument | Effect |
| :--- | :--- |
| `query=` | Search the web service |
| A link, such as `artist=` | Browse the web service |
| `source="dump"` | Read the dumps. Takes `path=`, `url=` and `snapshot=` |
| `limit=` | The largest number of rows |

`export_all(out_dir, configs, ...)` writes one file for each config and returns
the row counts.

Rows from a dump have only the values of the
[typed rows](bulk-dumps.md#read-typed-rows). Dates of artists are not in the rows.
A label row from a dump has no `musicbrainz_sort_name`.

A dataset that an earlier version of the library made from the dumps has wrong
label data. Export it again.

`export_jsonl` replaces the file when it starts. After an error, the file holds
the rows written before the error, so do not use it. There is no resume: run the
export again.

The licence of the data applies to a dataset. See
[PROVENANCE.md](../PROVENANCE.md).

---

[← Prev](bulk-dumps.md) · [Home](index.md) · [Next →](models.md)
