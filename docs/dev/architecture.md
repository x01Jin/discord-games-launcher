# Architecture

Discord Games Launcher pairs a Python backend with a React frontend inside a `pywebview` native window.

```text
React frontend (frontend/src)
└── window.pywebview.api (string-ID JSON contract)
    └── Bridge (launcher/bridge.py)
        ├── GameManager (launcher/game_manager.py)
        │   ├── DiscordAPIClient (launcher/api.py) -> discord.com detectable apps API
        │   ├── Database (launcher/database.py) -> SQLite (WAL mode)
        │   └── ProcessManager (launcher/process_manager.py)
        │       └── DummyGenerator (launcher/dummy_generator.py)
        ├── QuestService (launcher/quests/)
        │   ├── Game simulator path -> GameManager + DummyGenerator + ProcessManager
        │   └── Direct Discord path -> DiscordNative (launcher/discord_native/) over local CDP
        └── Updates (launcher/updates.py) -> GitHub Releases API + SHA-256 + atomic swap
```

## Components

- **Entry point (`main.py`)**: Enforces a single Windows instance via a named mutex (`Local\DiscordGamesLauncher`), cleans up `.old` update backups on launch, initializes all backend components, starts a background first-launch catalogue sync when `games_cache` is empty, creates the `pywebview` window, and releases processes, monitor threads, and the mutex on exit.
- **Frontend (`frontend/src/`, built to `frontend-dist/`)**: React 19, TypeScript, Vite 8, Tailwind CSS 4, React Query, and Zustand. Feature modules (`quests`, `running`, `catalogue`, `library`, `settings`) stay isolated; shared primitives, hooks, store, and `ErrorBoundary` live in `shared/`. See [UI](./ui.md).
- **Bridge (`launcher/bridge.py`)**: The single boundary between JS and Python. Validates all inbound IDs and payloads, converts exceptions into JSON error responses, and dispatches `dcgl` `CustomEvent` notifications (`library_changed`, `quests_changed`, `quest_progress`, `update_progress`). See [Bridge](./bridge.md).
- **Game manager (`launcher/game_manager.py`, `launcher/library_maintenance.py`)**: Handles catalogue sync, SQL paging/search (matching both game name and executable path), library add/remove, `ensure_game_in_library()` (used by quest simulator runs), direct game launch/stop, startup cleanup, and library repair.
- **Database (`launcher/database.py`, `launcher/database_schema.py`)**: SQLite with `journal_mode=WAL` and `busy_timeout=15000` so background quest monitoring and UI calls do not collide. Tables: `games_cache`, `user_library`, `executable_history`, `running_processes`, `cache_metadata`.
- **Dummy generator (`launcher/dummy_generator.py`)**: Copies prebuilt `templates/dist/DummyGame.exe` into `games/<game_id>/<expected_relative_path>` while verifying path containment inside `games/<game_id>/` so malformed upstream paths cannot traverse out.
- **Process manager (`launcher/process_manager.py`)**: Launches hidden/minimized dummy processes, tracks PIDs in SQLite, checks process liveness (filtering out zombie processes), verifies exact path segments to guard against PID reuse, and terminates child trees before parents.
- **Quest service (`launcher/quests/`)**: Supports both **Game simulator** (`dummy`) and **Direct Discord** (`heartbeat`) modes, standalone Catalogue quest runs when Discord is unpatched, two-lane queueing (play + video), account restriction guards, live progress pushing, Windows toast notifications, and clean thread teardown on shutdown. See [Quests](./quests.md).
- **Discord client access (`launcher/discord_native/`, `launcher/discord_setup.py`)**: Optional local loopback CDP client (`CdpConnection`, minimal RFC 6455) and reversible Windows shortcut/Run-key patcher.
- **Updates (`launcher/updates.py`)**: Checks GitHub Releases, validates download hosts against GitHub domains, streams `dcgl.exe` with live progress, verifies PE magic bytes and SHA-256 (`asset.digest` or `SHA256SUMS.txt`), prevents concurrent downloads, and hands off an atomic backup-and-swap PowerShell script that waits for both the Python child and PyInstaller bootloader parent PIDs before relaunching.

## Key design decisions

- **Copy-based dummy binaries**: One prebuilt `DummyGame.exe` template is copied and renamed per game at runtime. Nothing is compiled on the user's machine.
- **String IDs across the bridge**: Discord snowflake IDs exceed JavaScript's `2^53 - 1` safe integer limit, so every game ID crosses the bridge as a string and is validated strictly on input.
- **Works unpatched by default**: If Discord is not patched, `list_quests()` short-circuits cleanly without repeating loopback probes, and the Quests page automatically operates in Game simulator mode backed by the synced Discord catalogue.
- **Atomic rollback on self-update**: The updater renames the live `dcgl.exe` to `dcgl.exe.old` before moving the staged verified binary into place, restoring `.old` if the move fails so a broken swap never leaves the user without an executable.
