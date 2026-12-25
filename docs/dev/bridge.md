# Bridge

`launcher/bridge.py` is the only contract between the React frontend and the Python backend. Frontend calls go through `window.pywebview.api` (wrapped in `frontend/src/shared/api-client/bridge.ts`, which waits for each method to mount on startup). Backend push updates arrive as `window` `CustomEvent("dcgl")` events.

## App and updates

| Method | Input | Returns |
| --- | --- | --- |
| `get_app_info()` | - | `{version, repo_url, release_url, can_auto_update}` |
| `check_for_update(force?)` | bool (opt) | `{version, latest, update_available, notes, published_at, asset_name, download_url, asset_size, sha256, checksums_url, can_auto_update, repo_url, release_url, error}` (cached 1h unless `force=True`) |
| `get_update_state()` | - | `{stage, version, downloaded, total, percent, staged_path, verified, error}` |
| `install_update()` | - | `{ok, version?, verified?, message}`; downloads, verifies SHA-256, spawns swap helper, and requests app shutdown |
| `open_project_page(target?)` | `"repo"` or `"latest"` | `{ok, message}` |

## Catalogue and library

| Method | Input | Returns |
| --- | --- | --- |
| `list_games(limit, offset)` | ints | `{games, total}`, Windows-playable games paged in SQL |
| `search_games(query, limit)` | string, int | `{games}`, matches both game name and Windows executable path |
| `sync_catalogue()` | - | `{synced, count, skipped, message}` |
| `add_to_library(game_id)` | string ID | `{ok, message}` |
| `add_many(game_ids)` | string ID list | `{added, failed, message}` |
| `get_library()` | - | `{games}` with `is_running` flags |
| `remove_from_library(game_id)` | string ID | `{ok, message}` |
| `remove_many(game_ids)` | string ID list | `{removed, failed, message}` |
| `repair_library()` | - | `{ok, message, summary}` |
| `start_game(game_id)` | string ID | `{ok, message}` |
| `stop_game(game_id)` | string ID | `{ok, message}` |
| `stop_all_games()` | - | `{stopped}` |
| `get_running()` | - | `{running}` (string ID list) |
| `get_stats()` | - | `{cached_games, library_games, running_processes, executable_history, games_no_win_exes}` |

## Quests and Discord setup

| Method | Input | Returns |
| --- | --- | --- |
| `discord_status()` | - | `{installed, running, connected, channel, version, debug_port, silent, silent_wanted, silent_port, hint, error}` |
| `get_quests(force?)` | bool (opt) | `{connected, effective_method, quests, status, error, fetched_at, prefs, queue, ...}` |
| `connect_discord()` | - | `{ok, message}`; applies launch patch and restarts Discord (or starts it if closed) |
| `start_discord()` | - | `{ok, message}`; applies launch patch and starts Discord when closed |
| `open_quest_in_discord(quest_id)` | string | `{ok, message}` |
| `start_quest(quest_id)` | string ID | `{ok, message}`; runs play quest using configured `quest_method` (`dummy` or `heartbeat`) or queues behind active play run |
| `add_quest_to_library(quest_id)` | string ID | `{ok, message}`; adds a detected play quest's game to Library |
| `start_catalogue_quest(game_id, target_minutes?)` | string ID, int | `{ok, message}`; adds game to Library and starts a timed Game simulator quest run (works patched or unpatched) |
| `stop_quest(quest_id)` | string ID | `{ok, message}`; stops active play run (dummy or heartbeat) or video wait |
| `accept_quest(quest_id)` | string ID | `{ok, message}` |
| `claim_quest_reward(quest_id)` | string ID | `{ok, message, needs_user_action, claimed_in_client}` |
| `start_quest_queue(quest_ids?)` | string ID list | `{ok, message}` |
| `clear_quest_queue()` | - | `{ok, cleared}` |
| `skip_quest_watch()` | - | `{ok, message}` |
| `reorder_quest_queue(quest_ids?)` | string ID list | `{ok, message}` |
| `remove_from_quest_queue(quest_id)` | string ID | `{ok, message}` |
| `get_quest_prefs()` | - | `{ok, prefs}` (`{play_session_tail_min, run_mode, quest_method, test_mode}`) |
| `set_quest_prefs(values)` | object | `{ok, prefs, message}` |
| `silent_mode_status()` | - | `{port, enabled, wanted, patched, total, launchers}` |
| `enable_silent_mode()` | - | `{ok, message, updated, failed}` |
| `disable_silent_mode()` | - | `{ok, message, restored, failed, restarted}` |

## ID contract

Every game ID crossing to the frontend is serialized as a string to avoid JavaScript precision loss on 64-bit Discord snowflakes. Inbound IDs are validated by `Bridge._parse_game_id()` (rejects booleans, non-digits, zero/negative values, and integers outside signed 64-bit bounds).

## Push events (`dcgl` CustomEvent)

- `library_changed`: invalidates `library`, `catalogue`, `stats`, and `quests` queries.
- `quests_changed`: invalidates quest/library queries when runs start, finish, or claim.
- `quest_progress`: `{quest_id, credited, target, kind}` patches the single active row in React Query cache without triggering a full refetch.
- `update_progress`: `{stage, version, downloaded, total, percent, staged_path, verified, error}` updates `["update-progress"]` smoothly during in-app downloads.
