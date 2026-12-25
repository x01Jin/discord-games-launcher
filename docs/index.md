# Documentation

Discord Games Launcher is a Windows desktop app that simulates games so Discord displays them as playing, and completes Discord quests using either a simulated game executable or the optional local Discord connection.

## User guides

- [Download and setup](./user/installation.md)
- [Getting started](./user/getting-started.md)
- [Features](./user/features.md)
- [Troubleshooting](./user/troubleshooting.md)

## Developer docs

- [Architecture](./dev/architecture.md): modules, data flow, and startup lifecycle
- [Quests](./dev/quests.md): Game simulator mode, Direct Discord mode, queue, and launch patch
- [API](./dev/api.md): Discord detectable-games catalogue client
- [Database](./dev/database.md): SQLite schema, WAL mode, migrations, and queries
- [UI](./dev/ui.md): React pages, components, theme, and accessibility
- [Bridge](./dev/bridge.md): the `window.pywebview.api` contract and push events
- [Library maintenance](./dev/library-maintenance.md): startup cleanup, repair, and candidate refresh
- [Testing](./dev/testing.md): local test commands and CI checks
- [Logging](./dev/logging.md): log files and rotation
- [Build](./dev/build.md): packaging `dcgl.exe` and automated GitHub releases

## Stack

Python 3.12+ and `pywebview` for the desktop shell, React 19 with Vite 8 and Tailwind CSS 4 for the UI, SQLite (WAL mode) for storage, `httpx` for API and release downloads, `psutil` for process management, and a minimal RFC 6455 CDP client for reading Discord locally.

## Project layout

```text
discord-games-launcher/
├── .github/                # CI, Release, CodeQL, Dependabot, issue & PR templates
├── docs/                   # User and developer documentation
├── launcher/               # Python backend
│   ├── api.py              # Discord catalogue client
│   ├── bridge.py           # pywebview frontend API bridge
│   ├── database.py         # SQLite queries and caching
│   ├── database_schema.py  # Schema setup and migrations
│   ├── discord_native/     # Optional local Discord client reader (CDP)
│   ├── discord_setup.py    # Reversible Discord shortcut patcher
│   ├── discord_window.py   # Window focus and fallback claim helper
│   ├── dummy_generator.py  # Safe copy-based dummy executable generator
│   ├── game_manager.py     # Library and game launch orchestration
│   ├── library_maintenance.py # Startup cleanup and library repair
│   ├── logger.py           # Rotating log setup
│   ├── models.py           # Dataclasses for games and library entries
│   ├── notifications.py    # Windows toast notifications
│   ├── prefs.py            # Persistent settings in settings.json
│   ├── process_manager.py  # Process launch, verification, and cleanup
│   ├── quests/             # Dual-mode quest runner, queue, monitor, and video lane
│   ├── rpc_activity.py     # Local Discord IPC fallback
│   └── updates.py          # GitHub update check, SHA-256 verification, self-updater
├── frontend/               # React + TypeScript + Vite UI
│   └── src/
│       ├── App.tsx         # Shell, navigation, and ErrorBoundary
│       ├── modules/        # quests, running, catalogue, library, settings
│       └── shared/         # api-client, components, hooks, store, lib
├── templates/              # DummyGame.exe source and build script
├── tests/                  # pytest test suite
├── dcgl.spec               # PyInstaller packaging spec
├── pyproject.toml          # Ruff, Pyright, and pytest config
└── main.py                 # Entry point
```
