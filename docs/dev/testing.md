# Testing

Backend tests run with `pytest` (configured in `pyproject.toml`), linted by `ruff`, and typechecked by `pyright`. Frontend checks run with `oxlint`, TypeScript (`tsc -b`), `vite build`, and `npm audit`.

## Running locally

### Backend

```powershell
uv run --no-project --with-requirements requirements.txt ruff check launcher main.py templates tests
uv run --no-project --with-requirements requirements.txt pyright
uv run --no-project --with-requirements requirements.txt pytest -q
```

Useful `pytest` flags:

```powershell
pytest tests/test_quests.py -q     # run one file
pytest tests/ -x                   # stop on first failure
pytest tests/ -k "update" -v       # filter by test name
```

All unit tests run offline and without needing a prebuilt `templates/dist/DummyGame.exe` (temporary dummy templates are created per test).

### Frontend

```powershell
cd frontend
npm ci
npm audit --audit-level=moderate
npm run lint
npm run build
```

## Test suite map

| File | Coverage |
| --- | --- |
| `tests/test_api.py`, `test_api_versions.py` | Catalogue fetch, executable scoring, schema drift warnings |
| `tests/test_bridge_ids.py`, `test_bridge_quests.py` | String ID validation, quest bridge endpoints, catalogue quests, library sync |
| `tests/test_database.py`, `test_database_queries.py`, `test_migration.py` | SQLite schema, WAL/queries, name + executable search, in-place migration |
| `tests/test_discord_native.py`, `test_discord_setup.py`, `test_discord_window.py` | Port discovery, RFC 6455 CDP client, shortcut patching, window focus |
| `tests/test_dummy_generator.py` | Copy-based dummy generation, path-traversal containment |
| `tests/test_game_manager.py`, `test_repair.py`, `test_startup_cleanup.py` | Library CRUD, direct launch, cleanup, repair |
| `tests/test_notifications.py` | Windows toast XML/PowerShell builder |
| `tests/test_prefs.py` | `settings.json` persistence, clamping, `quest_method` validation |
| `tests/test_quests.py` | Heartbeat mode, Game simulator mode, unpatched catalogue quests, queues, suspension guard, test mode |
| `tests/test_updates.py` | Release parsing, trusted host check, SHA-256 verification, atomic swap script, `.old` cleanup |
| `tests/test_integration.py` | Full end-to-end backend flows |

## CI gates

`.github/workflows/ci.yml` runs all backend checks on `windows-latest`, all frontend checks (including `npm audit`) on `ubuntu-latest`, and a full Windows PyInstaller packaging smoke build on every push to `main` and every pull request.
