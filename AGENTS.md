# pymusicbrainz

## Map

| Path | Content |
| :--- | :--- |
| `pymusicbrainz/entity.py` | Lookup, search, browse, paging |
| `pymusicbrainz/transport.py` | Session, rate limit, Internet Archive fallback |
| `pymusicbrainz/bulk.py` | Dump download and streaming, column names |
| `pymusicbrainz/dataset.py` | JSON Lines export |
| `pymusicbrainz/models.py` | Entity classes |
| `pymusicbrainz/ids.py` | MBIDs and flat dictionaries |
| `tests/` | Offline tests, and tests marked `live` |
| `docs/` | Documentation, start at `docs/index.md` |

## Commands

```bash
uv venv .venv && uv pip install --python .venv/bin/python --prerelease=allow -e ".[test]"
.venv/bin/python -m pytest
```

## Rules

- Keep the request delay at 1.1 seconds or more.
- Tests without the `live` mark and the docs examples use no network. The examples
  run on `docs/fixtures/responses.json`.
- A change of the dump schema changes `bulk.COLUMNS`.
- Never edit `pymusicbrainz/version.py`.
