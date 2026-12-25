# Quests

Quest support lives in `launcher/quests/` (`service.py`, `model.py`, `play.py`, `watch.py`, `queue.py`, `monitor.py`) alongside the optional local Discord reader in `launcher/discord_native/` and shortcut patcher in `launcher/discord_setup.py`.

## Two execution modes (`quest_method`)

Stored in `%LOCALAPPDATA%\discord-games-launcher\settings.json` (`launcher/prefs.py`):

1. **Game simulator (`quest_method = "dummy"`)**:
   - Works both when Discord is patched and when Discord is unpatched.
   - Calls `GameManager.ensure_game_in_library()` to insert missing cache metadata (if needed), add the game to `user_library`, copy `DummyGame.exe` to `games/<game_id>/<expected_exe_path>`, and start it via `ProcessManager`.
   - When Discord is patched, the monitor polls Discord's `QuestStore` every `DUMMY_REFRESH_SECONDS` (15 s) to read real progress credited by Discord's native process scanner, stops the dummy process when the quest completes (or when progress ticks in `test_mode`), posts a Windows toast, waits the configured pause, and advances the queue.
   - When Discord is unpatched (`connected = False`), the Quests page defaults to Game simulator mode automatically. Users pick any game from Library or Catalogue via `start_catalogue_quest(game_id, target_minutes)` (tracked as `manual:<game_id>`). The monitor counts elapsed time, stops the dummy process when the target duration finishes (or runs until stopped when `target_minutes = 0`), and supports the same Running view and queue.

2. **Direct Discord (`quest_method = "heartbeat"`)**:
   - Available when the optional Discord launch patch is active and CDP is connected.
   - Auto-enrolls unaccepted quests via `/quests/{id}/enroll`, posts `/quests/{id}/heartbeat` every `PLAY_BEAT_SECONDS` (20 s), and optionally registers the game in `RunningGameStore` (or Discord IPC fallback) when `run_mode = "activity"`.
   - Stops early after `PLAY_STALL_BEATS` beats if Discord stops crediting progress, or after `TEST_MODE_BEATS` beats when `test_mode` is on.

## Account restriction guard

`QUESTS_EXPRESSION` reads `questAccessSuspendedUntil` and `questEnrollmentBlockedUntil` from Discord's `QuestStore`. When `suspended_until` is set:

- `QuestsPage` shows a warning banner with the restriction timestamp.
- `QuestService.start_quest()` refuses Direct Discord (`heartbeat`) runs and `QueueMixin._start_watching()` skips video progress posts so the app does not send requests against a restricted account.

## Local Discord reader (optional patch)

When enabled by the user, `launcher/discord_setup.py` appends `--remote-debugging-port=9223` (wrapped in `--process-start-args` for Squirrel `Update.exe` launchers) to Discord shortcuts and the `HKCU` Run value. `disable()` restores the original command lines and restarts a running Discord without the flag.

`DiscordNative.status()` probes candidate loopback ports with a `0.35s` timeout. When `status()["connected"]` is `False`, `QuestService.list_quests()` short-circuits immediately instead of re-probing ports, keeping UI refreshes fast even when Discord is unpatched.

## Two-lane queue and video quests

- Play quests run one at a time in the play lane with a randomized inter-quest pause (`play_session_tail_min`, 0 to 30 minutes).
- Desktop (`WATCH_VIDEO`) and mobile (`WATCH_VIDEO_ON_MOBILE`) video quests run in a separate video lane, posting `/quests/{id}/video-progress` every 7 to 9.5 seconds and resuming from existing progress.
- `RunningPage` renders both active runs and both pending lanes (`watch` + `watch_mobile` under Videos, `play` under Games).

## Rewards and claiming

`claim_quest_reward()` tries Discord's internal claim action first (which triggers Discord's own captcha modal when needed), then falls back to `POST /quests/{id}/claim-reward`, and if Discord requires user interaction, focuses the Discord window and clicks that quest's Claim button (`launcher/discord_window.py`). Successful raw claims apply a 180-second local overlay (`CLAIM_OVERLAY_SECONDS`) so the row flips to Done immediately while Discord refreshes its store.

## Quest preferences (`launcher/prefs.py`)

| Key | Allowed values | Default |
| --- | --- | --- |
| `quest_method` | `"heartbeat"`, `"dummy"` | `"heartbeat"` (auto-falls back to `"dummy"` when unpatched) |
| `run_mode` | `"activity"`, `"silent"` | `"activity"` |
| `play_session_tail_min` | `0..30` | `2` |
| `test_mode` | `bool` | `False` |

## Notifications and shutdown

Finished quests post Windows toasts via PowerShell 5.1 (`launcher/notifications.py`). On `QuestService.shutdown()`, active dummy processes are stopped (or terminal heartbeats sent in Direct Discord mode) and the monitor thread is joined cleanly before `main.py` exits.
