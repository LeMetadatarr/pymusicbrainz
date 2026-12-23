# pymusicbrainz documentation

<!-- agent-hint
covers: the list of documentation pages
source: docs/*.md
generated: no
verify: diff <(ls docs/*.md | grep -v index.md | sed 's|docs/||' | sort) <(grep -o '](\([a-z-]*\.md\))' docs/index.md | tr -d '()]' | sort -u)
see: ../README.md
-->

## Pages

| Page | Content |
| :--- | :--- |
| [Web service](webservice.md) | Lookup, search, browse, errors, the archive fallback |
| [Bulk dumps](bulk-dumps.md) | Read the full data dumps |
| [Datasets](dataset.md) | JSON Lines export |
| [Models](models.md) | The fields of each entity |
| [IDs](ids.md) | MBIDs and flat identifier dictionaries |

The [README](../README.md) holds the install commands and the quickstart.

---

[Next →](webservice.md)
