from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from launcher import prefs as quest_prefs
from launcher.discord_native import DiscordNative, DiscordNativeError, QuestApiError
from launcher.game_manager import GameManager
from launcher.rpc_activity import DiscordRpcActivity

from .model import (
    CACHE_TTL_SECONDS,
    CLAIM_OVERLAY_SECONDS,
    DEFAULT_MANUAL_TARGET_MINUTES,
    EMPTY_CACHE_TTL_SECONDS,
    MANUAL_QUEST_PREFIX,
    MAX_MANUAL_TARGET_MINUTES,
    PLAY_BEAT_SECONDS,
    PROGRESS_PUSH_SECONDS,
    _application_id,
    _asset_url,
    _parse_time,
    _sort_key,
    derive_executable_name,
)
from .monitor import MonitorMixin
from .play import PlayMixin
from .queue import QueueMixin
from .rng import QuestRng
from .watch import WatchMixin


class QuestService(MonitorMixin, PlayMixin, WatchMixin, QueueMixin):
    def __init__(
        self,
        game_manager: GameManager,
        native: DiscordNative | None = None,
        logger=None,
        ttl: float = CACHE_TTL_SECONDS,
        prefs_path: Path | None = None,
        monitor: bool = True,
        activity: DiscordRpcActivity | None = None,
        notifier=None,
        rng: QuestRng | None = None,
    ):
        self.manager = game_manager
        self.native = native or DiscordNative(logger=logger)
        self._rpc = activity or DiscordRpcActivity(logger=logger)
        self._rng = rng or QuestRng()
        self.notifier = notifier
        self.on_change = None
        self.on_progress = None
        self.logger = logger
        self.ttl = ttl
        self.prefs_path = prefs_path
        self._lock = threading.Lock()
        self._payload: dict[str, Any] | None = None
        self._fetched_at = 0.0

        self._live: dict[str, dict[str, Any]] = {}
        self._last_push = 0.0
        self._last_pushed: dict[str, float] = {}

        self._skipped: set[str] = set()
        self._failures: dict[str, int] = {}
        self._retry_at: dict[str, float] = {}
        self._claimed: dict[str, float] = {}
        self._orbs_bonus = 0
        self._orbs_base: int | None = None

        self._run_lock = threading.Lock()
        self._playing: str | None = None
        self._playing_app: int | None = None
        self._playing_exe = ""
        self._playing_name = ""
        self._playing_reward: str | None = None
        self._playing_target = 0
        self._playing_task = ""
        self._playing_at = 0.0
        self._playing_via = quest_prefs.QUEST_METHOD_HEARTBEAT
        self._playing_manual = False
        self._playing_start_progress = 0
        self._manual_quests: dict[str, dict[str, Any]] = {}
        self._beats = 0
        self._idle_beats = 0
        self._last_credited: int | None = None
        self._beat_next = 0.0
        self._activity_shown = False
        self._privacy_suppressed = False
        self._play_ready_at = 0.0
        self._tail_app: int | None = None
        self._tail_via: str | None = None
        self._tail_activity_shown = False
        self._tail_name = ""
        self._queue: list[str] = []
        self._notified: set[str] = set()
        self._watching: str | None = None
        self._watching_name = ""
        self._watching_reward: str | None = None
        self._watching_at = 0.0
        self._watching_task = ""
        self._watching_target = 0
        self._watch_posts = 0
        self._watch_seconds = 0.0
        self._watch_last = 0.0
        self._watch_next = 0.0
        self._watch_checked_at = 0.0
        self._watch_pause_chance = 0.0
        self._watch_paused_until = 0.0
        self._watch_pause_count = 0
        self._monitor_enabled = monitor
        self._monitor_thread: threading.Thread | None = None
        self._monitor_stop = threading.Event()
        self._monitor_wake = threading.Event()

    def _cached_payload(self) -> dict[str, Any] | None:
        if self._payload is None:
            return None
        ttl = self.ttl
        try:
            if int(self._payload.get("questCount") or 0) <= 0:
                ttl = min(ttl, EMPTY_CACHE_TTL_SECONDS)
        except (TypeError, ValueError):
            pass
        if time.monotonic() - self._fetched_at > ttl:
            return None
        return self._payload

    def invalidate(self) -> None:
        with self._lock:
            self._payload = None
            self._fetched_at = 0.0

    def _refresh(self, force: bool) -> dict[str, Any]:
        with self._lock:
            if not force:
                cached = self._cached_payload()
                if cached is not None:
                    return cached
            payload = self.native.read_quests()
            self._payload = payload
            self._fetched_at = time.monotonic()
            return payload

    def status(self) -> dict[str, Any]:
        state = self.native.status()
        state["cached"] = self._cached_payload() is not None
        state["fetched_at"] = self._fetched_at or None
        return state

    def _test_mode(self) -> bool:
        try:
            return bool(self.prefs().get(quest_prefs.TEST_MODE))
        except (OSError, ValueError):
            return False

    def _track_progress(
        self, quest_id: str | None, credited: Any, target: Any, kind: str
    ) -> None:
        if quest_id is None or credited is None:
            return
        try:
            value = float(credited)
            limit = float(target or 0)
        except (TypeError, ValueError):
            return
        if value < 0:
            return
        with self._run_lock:
            self._live[str(quest_id)] = {
                "credited": value,
                "target": max(0.0, limit),
                "kind": kind,
                "at": time.monotonic(),
            }

    def _suspended_until(self) -> str | None:
        with self._lock:
            payload = self._payload
        if not isinstance(payload, dict):
            return None
        value = payload.get("suspendedUntil")
        return str(value) if value else None

    def _is_suspended(self) -> bool:
        return self._suspended_until() is not None

    def _live_values(self, now: float) -> dict[str, float]:
        with self._run_lock:
            playing = self._playing
            watching = self._watching
            playing_via = self._playing_via
            playing_manual = self._playing_manual
            playing_at = self._playing_at
            entries = {
                quest_id: dict(entry)
                for quest_id, entry in self._live.items()
                if quest_id in (playing, watching)
            }
        values: dict[str, float] = {}
        for quest_id, entry in entries.items():
            credited = float(entry.get("credited") or 0.0)
            if quest_id == playing:
                if playing_manual:
                    credited = max(credited, max(0.0, now - playing_at))
                elif playing_via == quest_prefs.QUEST_METHOD_HEARTBEAT:
                    since = max(0.0, now - float(entry.get("at") or now))
                    credited += min(since, PLAY_BEAT_SECONDS)
            target = float(entry.get("target") or 0.0)
            if target > 0:
                credited = min(credited, target)
            values[quest_id] = credited
        return values

    def _push_progress(self, now: float) -> None:
        if self.on_progress is None:
            return
        if now - self._last_push < PROGRESS_PUSH_SECONDS:
            return
        self._last_push = now
        values = self._live_values(now)
        with self._run_lock:
            self._last_pushed = {
                key: value for key, value in self._last_pushed.items() if key in values
            }
        for quest_id, credited in values.items():
            previous = self._last_pushed.get(quest_id)
            if previous is not None and int(previous) == int(credited):
                continue
            self._last_pushed[quest_id] = credited
            with self._run_lock:
                entry = dict(self._live.get(quest_id) or {})
            try:
                self.on_progress(
                    {
                        "quest_id": quest_id,
                        "credited": round(credited, 1),
                        "target": float(entry.get("target") or 0.0),
                        "kind": str(entry.get("kind") or ""),
                    }
                )
            except Exception as exc:
                self._log("warning", f"Could not push quest progress: {exc}")

    def _forget_progress(self, quest_id: str) -> None:
        with self._run_lock:
            self._live.pop(quest_id, None)
            self._last_pushed.pop(quest_id, None)

    def _remember_claim(self, quest: dict[str, Any]) -> None:
        quest_id = str(quest.get("id") or "")
        if not quest_id:
            return
        reward = quest.get("reward") or {}
        orbs = reward.get("orbs")
        with self._run_lock:
            self._claimed[quest_id] = time.monotonic() + CLAIM_OVERLAY_SECONDS
            payload = self._payload or {}
            balance = payload.get("orbs")
            if (
                isinstance(orbs, int)
                and not isinstance(orbs, bool)
                and orbs > 0
                and isinstance(balance, int)
                and not isinstance(balance, bool)
            ):
                if self._orbs_base is None:
                    self._orbs_base = balance
                self._orbs_bonus += orbs

    def _claim_overlay(self, quests: list[dict[str, Any]]) -> None:
        now = time.monotonic()
        with self._run_lock:
            active = {
                quest_id: until
                for quest_id, until in self._claimed.items()
                if until > now
            }
            self._claimed = active
            for quest in quests:
                if quest.get("claimed"):
                    active.pop(str(quest.get("id")), None)
        for quest in quests:
            if str(quest.get("id")) not in active:
                continue
            quest["claimed"] = True
            quest["claimable"] = False
            quest["action"] = "done"

    def _orbs_value(self, balance: Any) -> int | None:
        if not isinstance(balance, int) or isinstance(balance, bool):
            return None
        with self._run_lock:
            bonus = self._orbs_bonus
            base = self._orbs_base
            if bonus and base is not None and balance != base:
                self._orbs_bonus = 0
                self._orbs_base = None
                bonus = 0
        return balance + bonus

    def _manual_entries(
        self,
        library_ids: set[int],
        queued_set: set[str],
        playing: str | None,
        live: dict[str, float],
    ) -> list[dict[str, Any]]:
        with self._run_lock:
            items = [dict(item) for item in self._manual_quests.values()]
        entries: list[dict[str, Any]] = []
        for item in items:
            quest_id = str(item.get("id") or "")
            app_id = _application_id(item.get("application_id"))
            is_active = quest_id == playing
            is_queued = quest_id in queued_set
            if not is_active and not is_queued:
                continue
            credited = int(live.get(quest_id, item.get("progress_seconds") or 0))
            target = int(item.get("target_seconds") or 0)
            progress = round(min(1.0, credited / target), 4) if target > 0 else 0.0
            entry = dict(item)
            entry["in_library"] = app_id is not None and app_id in library_ids
            entry["is_running"] = bool(
                app_id is not None
                and self._safe(lambda gid=app_id: self.manager.process_mgr.is_running(gid), False)
            )
            entry["queued"] = is_queued
            entry["state"] = "running" if is_active else "ready"
            entry["action"] = "stop" if is_active else "run"
            entry["progress_seconds"] = credited
            entry["progress"] = progress
            entry["run_via"] = quest_prefs.QUEST_METHOD_DUMMY
            entries.append(entry)
        return entries

    def _unconnected_listing(
        self, status: dict[str, Any], error: str | None
    ) -> dict[str, Any]:
        library_ids = self._safe(lambda: self.manager.db.get_library_ids(), set())
        with self._run_lock:
            queued = list(self._queue)
            playing = self._playing
            watching = self._watching
        queued_set = set(queued)
        live = self._live_values(time.monotonic())
        manual = self._manual_entries(library_ids, queued_set, playing, live)
        return {
            "connected": False,
            "effective_method": quest_prefs.QUEST_METHOD_DUMMY,
            "quests": manual,
            "status": status,
            "error": error,
            "fetched_at": None,
            "prefs": self.prefs(),
            "queue": {
                "ids": queued,
                "active": playing or watching,
                "watching": watching,
            },
        }

    def list_quests(self, force: bool = False) -> dict[str, Any]:
        status = self.native.status()
        if not status.get("running") or not status.get("connected"):
            self.invalidate()
            return self._unconnected_listing(status, error=None)

        try:
            payload = self._refresh(force)
        except DiscordNativeError as exc:
            self.invalidate()
            status = self.native.status()
            return self._unconnected_listing(status, error=str(exc))

        self.repair_suppressed_activity()

        raw_quests = [q for q in payload.get("quests", []) if isinstance(q, dict)]
        app_ids = [
            app_id
            for app_id in (_application_id(q.get("applicationId")) for q in raw_quests)
            if app_id is not None
        ]
        games = self._games_by_id(app_ids)

        library_ids = self._safe(lambda: self.manager.db.get_library_ids(), set())

        quests = []
        for quest in raw_quests:
            app_id = _application_id(quest.get("applicationId"))
            quests.append(
                self._decorate(
                    quest,
                    games.get(app_id) if app_id is not None else None,
                    library_ids,
                )
            )
        with self._run_lock:
            queued = list(self._queue)
            playing = self._playing
            watching = self._watching
            playing_via = self._playing_via
        if watching is not None:
            queued.insert(0, watching)
        queued_set = set(queued)
        live = self._live_values(time.monotonic())
        for quest in quests:
            quest_id = str(quest.get("id") or "")
            quest["queued"] = quest_id in queued_set
            if quest_id == playing or quest_id == watching:
                quest["state"] = "running"
                quest["action"] = "stop"
                if quest_id == playing:
                    quest["run_via"] = playing_via
            credited = live.get(quest_id)
            if credited is None:
                continue

            quest["progress_seconds"] = max(
                int(quest.get("progress_seconds") or 0), int(credited)
            )
            target = int(quest.get("target_seconds") or 0)
            if target > 0:
                quest["progress"] = round(
                    min(1.0, quest["progress_seconds"] / target), 4
                )
        manual = self._manual_entries(library_ids, queued_set, playing, live)
        existing_ids = {q.get("id") for q in quests}
        for item in manual:
            if item.get("id") not in existing_ids:
                quests.append(item)
        self._claim_overlay(quests)
        quests.sort(key=_sort_key)
        self._announce_completed(quests)

        prefs = self.prefs()
        effective_method = (
            quest_prefs.QUEST_METHOD_DUMMY
            if prefs.get(quest_prefs.QUEST_METHOD) == quest_prefs.QUEST_METHOD_DUMMY
            else quest_prefs.QUEST_METHOD_HEARTBEAT
        )

        return {
            "connected": True,
            "effective_method": effective_method,
            "quests": quests,
            "status": status,
            "error": None,
            "fetched_at": self._fetched_at,
            "account": payload.get("account"),
            "suspended_until": payload.get("suspendedUntil"),
            "enrollment_blocked_until": payload.get("enrollmentBlockedUntil"),
            "total_quests": payload.get("questCount", len(quests)),
            "orbs": self._orbs_value(payload.get("orbs")),
            "prefs": prefs,
            "queue": {
                "ids": queued,
                "active": playing or watching,
                "watching": watching,
            },
        }

    def _games_by_id(self, app_ids: list[int]) -> dict[int, Any]:
        if not app_ids:
            return {}
        unique = sorted(set(app_ids))
        try:
            return self.manager.db.get_games(unique)
        except Exception:
            return {}

    @staticmethod
    def _safe(call, default):
        try:
            return call()
        except Exception:
            return default

    def _decorate(
        self, quest: dict[str, Any], game, library_ids: set[int]
    ) -> dict[str, Any]:
        app_id = _application_id(quest.get("applicationId"))
        game_name = str(quest.get("gameName") or "Unknown game")
        activity_name = str(getattr(game, "name", "") or game_name)
        kind = str(quest.get("kind") or "play")
        playable = kind == "play"
        watchable = kind in ("watch", "watch_mobile")

        executables: list[dict[str, Any]] = []
        icon_hash: str | None = None
        if game is not None and playable:
            icon_hash = game.icon_hash
            try:
                executables = self.manager.api.get_best_win32_executables(
                    game.executables
                )
            except Exception:
                executables = []
        if not executables and playable:
            executables = [
                {"name": derive_executable_name(game_name), "os": "win32", "is_launcher": False}
            ]

        target = int(quest.get("target") or 0)
        progress = int(quest.get("progress") or 0)
        target = max(0, target)
        ratio = 0.0 if target <= 0 else min(1.0, max(0.0, progress / target))

        expires_at = _parse_time(quest.get("expiresAt"))
        now = datetime.now(timezone.utc)
        seconds_left = (
            int((expires_at - now).total_seconds()) if expires_at is not None else None
        )
        completed = bool(quest.get("completedAt")) or (
            target > 0 and progress >= target
        )
        expired = seconds_left is not None and seconds_left <= 0
        claimed = bool(quest.get("claimedAt"))
        claimable = completed and not claimed

        enrolled = bool(quest.get("enrolledAt"))

        in_library = app_id is not None and app_id in library_ids

        if completed:
            state = "completed"
        elif expired:
            state = "expired"
        elif not playable:
            state = "ready"
        elif app_id is None:
            state = "unresolved"
        else:
            state = "ready"

        if completed and not claimed:
            action = "claim"
        elif completed or expired:
            action = "done"
        elif not playable and not watchable:
            action = "mobile"
        elif playable and app_id is None:
            action = "unsupported"
        else:
            action = "run" if playable else "open"

        video = quest.get("video") or {}
        return {
            "id": str(quest.get("id") or ""),
            "name": str(quest.get("name") or game_name),
            "game_name": game_name,
            "activity_name": activity_name,
            "publisher": quest.get("publisher"),
            "kind": kind,
            "task_key": quest.get("taskKey"),
            "enrolled": enrolled,
            "action": action,
            "video_url": _asset_url(video.get("url")),
            "video_thumbnail": _asset_url(video.get("thumbnail")),
            "application_id": str(app_id) if app_id is not None else None,
            "icon_hash": icon_hash,
            "tile_url": _asset_url(quest.get("tile")),
            "hero_url": _asset_url(quest.get("hero")),
            "logotype_url": _asset_url(quest.get("logotype")),
            "accent": quest.get("accent"),
            "expires_at": expires_at.isoformat() if expires_at else None,
            "seconds_left": seconds_left,
            "target_seconds": target,
            "progress_seconds": progress,
            "progress": round(ratio, 4),
            "task_keys": [str(k) for k in quest.get("taskKeys") or []],
            "reward": {
                "label": quest.get("rewardName"),
                "labels": [
                    str(label) for label in (quest.get("rewardNames") or []) if label
                ],
                "orbs": quest.get("rewardOrbs"),
                "premium_orbs": quest.get("rewardPremiumOrbs"),
                "avatar_decoration": bool(quest.get("rewardAvatarDecoration")),
                "in_game": bool(quest.get("rewardInGame")),
            },
            "executables": [str(e.get("name", "")) for e in executables if e.get("name")],
            "process_name": str(executables[0].get("name", "")) if executables else None,
            "in_library": in_library,
            "is_running": bool(
                app_id is not None
                and self._safe(
                    lambda gid=app_id: self.manager.process_mgr.is_running(gid), False
                )
            ),
            "source": "discord",
            "state": state,
            "claimed": claimed,
            "claimable": claimable,
        }

    def quest_labels(self, quest_id: str) -> tuple[str, str]:
        quest = self._find(quest_id)
        if quest is None:
            return "", ""
        return str(quest.get("name") or ""), str(quest.get("game_name") or "")

    def _find(self, quest_id: str) -> dict[str, Any] | None:
        wanted = str(quest_id)
        with self._run_lock:
            manual = self._manual_quests.get(wanted)
        if manual is not None:
            return dict(manual)
        for quest in self.list_quests().get("quests", []):
            if quest.get("id") == wanted:
                return quest
        for quest in self.list_quests(force=True).get("quests", []):
            if quest.get("id") == wanted:
                return quest
        return None

    def add_quest_to_library(self, quest_id: str) -> tuple[bool, str]:
        quest = self._find(quest_id)
        if quest is None:
            return False, "That quest is no longer in Discord's list"
        if quest.get("kind") != "play":
            return False, "Only game quests can be added to the library"
        app_id = _application_id(quest.get("application_id"))
        if app_id is None:
            return False, "Discord did not send an application id for that quest"
        ok, message = self._ensure_quest_in_library(quest, app_id)
        if ok:
            self.invalidate()
            self._changed()
        return ok, message

    def start_catalogue_quest(
        self,
        game_id: int,
        target_minutes: int = DEFAULT_MANUAL_TARGET_MINUTES,
    ) -> tuple[bool, str]:
        game = self.manager.get_game(game_id)
        if game is None:
            return False, "Game not found in catalogue. Sync the catalogue first."
        try:
            minutes = int(target_minutes)
        except (TypeError, ValueError):
            minutes = DEFAULT_MANUAL_TARGET_MINUTES
        minutes = max(0, min(MAX_MANUAL_TARGET_MINUTES, minutes))

        ok, lib_msg = self.manager.ensure_game_in_library(game_id)
        if not ok:
            return False, lib_msg

        win_exes = self.manager.api.get_best_win32_executables(game.executables)
        exe_names = [str(e.get("name", "")) for e in win_exes if e.get("name")]
        if not exe_names:
            exe_names = [derive_executable_name(game.name)]

        quest_id = f"{MANUAL_QUEST_PREFIX}{game_id}"
        manual_quest: dict[str, Any] = {
            "id": quest_id,
            "name": game.name,
            "game_name": game.name,
            "activity_name": game.name,
            "publisher": None,
            "kind": "play",
            "task_key": "PLAY_ON_DESKTOP",
            "enrolled": True,
            "action": "run",
            "video_url": None,
            "video_thumbnail": None,
            "application_id": str(game_id),
            "icon_hash": game.icon_hash,
            "tile_url": None,
            "hero_url": None,
            "logotype_url": None,
            "accent": None,
            "expires_at": None,
            "seconds_left": None,
            "target_seconds": minutes * 60,
            "progress_seconds": 0,
            "progress": 0.0,
            "task_keys": ["PLAY_ON_DESKTOP"],
            "reward": {
                "label": None,
                "labels": [],
                "orbs": None,
                "premium_orbs": None,
                "avatar_decoration": False,
                "in_game": False,
            },
            "executables": exe_names,
            "process_name": exe_names[0],
            "in_library": True,
            "is_running": False,
            "source": "catalogue",
            "state": "ready",
            "claimed": False,
            "claimable": False,
            "queued": False,
        }
        with self._run_lock:
            self._manual_quests[quest_id] = manual_quest
            self._skipped.discard(quest_id)
            self._failures.pop(quest_id, None)
            playing = self._playing
        if playing == quest_id:
            return True, f"{game.name} is already running"
        if playing is not None:
            added = self._enqueue(quest_id)
            self._start_monitor()
            self._changed()
            if not added:
                return True, f"{game.name} is already in the queue"
            return True, f"Queued {game.name} behind the running quest"
        return self._begin_play(manual_quest, game_id, force_dummy=True)

    def start_quest(self, quest_id: str) -> tuple[bool, str]:
        quest = self._find(quest_id)
        if quest is None:
            return False, "That quest is no longer in Discord's list"
        if quest.get("state") == "completed":
            return False, "That quest is already complete"
        if quest.get("state") == "expired":
            return False, "That quest has expired"
        if quest.get("kind") != "play":
            return False, "That quest is not completed by playing a game"

        app_id = _application_id(quest.get("application_id"))
        if app_id is None:
            return False, "Discord did not send an application id for that quest"

        is_manual = quest.get("source") == "catalogue"
        if (
            not is_manual
            and self._quest_method() == quest_prefs.QUEST_METHOD_HEARTBEAT
            and self._is_suspended()
        ):
            until = self._suspended_until()
            return (
                False,
                f"Discord has restricted quests on this account ({until}). "
                "Switch to Dummy exe mode in Settings or wait until the restriction lifts.",
            )

        with self._run_lock:
            self._skipped.discard(quest_id)
            self._failures.pop(quest_id, None)
            playing = self._playing
        if playing == quest_id:
            return True, "That quest is already running"
        if playing is not None:
            added = self._enqueue(quest_id)
            self._start_monitor()
            if not added:
                return True, "That quest is already in the queue"
            return True, "Queued behind the running quest"

        if not is_manual and not quest.get("enrolled"):
            try:
                self.native.accept_quest(quest_id)
            except (DiscordNativeError, OSError) as exc:
                return False, f"Discord would not accept that quest: {exc}"
            quest["enrolled"] = True
            self.invalidate()

        return self._begin_play(quest, app_id, force_dummy=is_manual)

    def accept_quest(self, quest_id: str) -> tuple[bool, str]:
        quest = self._find(quest_id)
        if quest is None:
            return False, "That quest is no longer in Discord's list"
        if quest.get("state") == "completed":
            return False, "That quest is already complete"
        if quest.get("state") == "expired":
            return False, "That quest has expired"
        if quest.get("enrolled"):
            return True, "That quest is already accepted"
        try:
            self.native.accept_quest(quest_id)
        except (DiscordNativeError, OSError) as exc:
            return False, f"Discord would not accept that quest: {exc}"
        self.invalidate()
        return True, "Quest accepted"

    def claim_reward(self, quest_id: str) -> tuple[bool, str, bool]:
        quest = self._find(quest_id)
        if quest is None:
            return False, "That quest is no longer in Discord's list", False
        if quest.get("claimed"):
            return True, "That reward is already claimed", False
        if not quest.get("claimable"):
            return False, "That quest is not finished yet", False
        try:
            result = self.native.claim_quest_reward(quest_id)
        except QuestApiError as exc:
            if getattr(exc, "captcha", False):
                return (
                    False,
                    "Discord wants a captcha. Solve it in the Discord window.",
                    True,
                )
            detail = str(exc)
            code = getattr(exc, "code", None)
            if code:
                detail += f", code {code}"
            self._log(
                "warning",
                f"Discord refused the claim for {quest.get('name')!r}: {detail}",
            )
            if str(code) == "10008":
                return (
                    False,
                    (
                        "Discord refused the claim with Unknown Message (10008). "
                        "The client's Claim button gets the same refusal, so retry later."
                    ),
                    False,
                )
            return (
                False,
                (
                    f"Discord refused the claim ({detail}). "
                    "Claim it from Discord's Quests page."
                ),
                True,
            )
        except (DiscordNativeError, OSError) as exc:
            self._log(
                "warning",
                f"Could not reach Discord to claim {quest.get('name')!r}: {exc}",
            )
            if "DevTools call in time" in str(exc):
                return (
                    False,
                    (
                        "Discord is showing a captcha. Solve it in the Discord "
                        "window; the claim finishes there."
                    ),
                    False,
                )
            return (
                False,
                f"Could not reach Discord ({exc}). Claim it in the Discord window.",
                True,
            )
        if isinstance(result, dict) and result.get("triggered"):
            self.invalidate()
            self._changed()
            self._log("info", f"Sent the claim for {quest.get('name')!r} to Discord")
            return (
                True,
                "Claim sent to Discord. Solve the captcha there if one appears.",
                False,
            )
        self._remember_claim(quest)
        self.invalidate()
        self._log("info", f"Claimed the reward for {quest.get('name')!r}")
        self._changed()
        return True, "Reward claimed", False

    def stop_quest(self, quest_id: str) -> tuple[bool, str]:
        with self._run_lock:
            watching = self._watching
            playing = self._playing
        if watching is not None and quest_id == watching:
            self._stop_watching(quest_id, "Stopped watching the video")
            return True, "Stopped watching the video"
        if playing is not None and quest_id == playing:
            self._stop_playing("Stopped the quest session", tail=False)
            return True, "Stopped the quest session"
        quest = self._find(quest_id)
        if quest is None:
            return False, "That quest is no longer in Discord's list"
        return False, "That quest is not running"

    def prefs(self) -> dict[str, Any]:
        return quest_prefs.load(self.prefs_path)

    def update_prefs(self, values: dict[str, Any]) -> dict[str, Any]:
        saved = quest_prefs.save(values, self.prefs_path)
        if quest_prefs.RUN_MODE in values:
            self.sync_privacy_mode()
        return saved

    def shutdown(self) -> None:
        self._finish_tail(restore_privacy=False)
        with self._run_lock:
            self._live.clear()
            playing = self._playing
            app_id = self._playing_app
            executable = self._playing_exe
            playing_via = self._playing_via
            shown = self._activity_shown
        if playing_via == quest_prefs.QUEST_METHOD_DUMMY:
            if app_id is not None and self.manager.process_mgr.is_running(app_id):
                self.manager.stop_game(app_id)
        else:
            if shown:
                self._hide_activity()
            if playing is not None and app_id is not None:
                try:
                    self.native.send_heartbeat(
                        playing, app_id, executable, terminal=True
                    )
                except (DiscordNativeError, OSError) as exc:
                    self._log("warning", f"Could not close the quest session: {exc}")
        self._restore_activity_sharing()
        self._monitor_stop.set()
        self._monitor_wake.set()
        with self._run_lock:
            monitor_thread = self._monitor_thread
            self._monitor_thread = None
        if monitor_thread is not None and monitor_thread.is_alive():
            if monitor_thread is not threading.current_thread():
                monitor_thread.join(timeout=2.0)
        with self._run_lock:
            self._playing = None
            self._playing_app = None
            self._playing_exe = ""
            self._playing_name = ""
            self._playing_reward = None
            self._playing_via = quest_prefs.QUEST_METHOD_HEARTBEAT
            self._playing_manual = False
            self._playing_start_progress = 0
            self._manual_quests.clear()
            self._activity_shown = False
            self._watching = None
            self._watching_name = ""
            self._watching_reward = None
            self._queue.clear()
            self._play_ready_at = 0.0
            self._watch_seconds = 0.0
            self._watch_last = 0.0
            self._watch_next = 0.0
            self._watch_checked_at = 0.0

    def _log(self, level: str, message: str) -> None:
        if self.logger is None:
            return
        try:
            getattr(self.logger, level)(message)
        except (AttributeError, OSError):
            pass

    def _changed(self) -> None:
        if self.on_change is None:
            return
        try:
            self.on_change()
        except Exception as exc:
            self._log("warning", f"Could not push the quest change: {exc}")

    @staticmethod
    def _reward_label(quest: dict[str, Any]) -> str | None:
        reward = quest.get("reward") or {}
        orbs = reward.get("orbs")
        if isinstance(orbs, int) and not isinstance(orbs, bool) and orbs > 0:
            return f"{orbs:,} Orbs"
        label = reward.get("label")
        return str(label) if label else None

    def _notify_finished(
        self, name: str, reward: str | None, quest_id: str | None = None
    ) -> None:
        key = str(quest_id) if quest_id else None
        if key is not None:
            with self._run_lock:
                if key in self._notified:
                    return
                self._notified.add(key)
        if self.notifier is None:
            return
        try:
            self.notifier.quest_finished(name, reward)
        except Exception as exc:
            self._log("warning", f"Could not announce the finished quest: {exc}")

    def _announce_completed(self, quests: list[dict[str, Any]]) -> None:
        for quest in quests:
            if quest.get("state") != "completed" or quest.get("claimed"):
                continue
            quest_id = quest.get("id")
            if not quest_id:
                continue
            reward = self._reward_label(quest)
            self._notify_finished(str(quest.get("name") or ""), reward, quest_id)
