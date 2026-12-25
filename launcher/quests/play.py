from __future__ import annotations

import inspect
import time
from typing import Any

from launcher import prefs as quest_prefs
from launcher.discord_native import DiscordNativeError
from launcher.rpc_activity import RpcError

from .model import (
    DUMMY_REFRESH_SECONDS,
    PLAY_BEAT_SECONDS,
    PLAY_STALL_BEATS,
    PLAY_TIMEOUT_SECONDS,
    TEST_MODE_BEATS,
    derive_executable_name,
)


def _credited_seconds(result: Any) -> int | None:
    value = (result or {}).get("credited")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


class PlayMixin:
    def _mode(self) -> str:
        try:
            mode = str(self.prefs().get(quest_prefs.RUN_MODE) or "")
        except (OSError, ValueError):
            return quest_prefs.MODE_ACTIVITY
        return mode if mode in quest_prefs.RUN_MODES else quest_prefs.MODE_ACTIVITY

    def _quest_method(self) -> str:
        try:
            method = str(self.prefs().get(quest_prefs.QUEST_METHOD) or "")
        except (OSError, ValueError):
            return quest_prefs.QUEST_METHOD_HEARTBEAT
        return (
            method
            if method in quest_prefs.QUEST_METHODS
            else quest_prefs.QUEST_METHOD_HEARTBEAT
        )

    def _ensure_quest_in_library(
        self, quest: dict[str, Any], app_id: int
    ) -> tuple[bool, str]:
        game_name = str(
            quest.get("activity_name")
            or quest.get("game_name")
            or quest.get("name")
            or f"Game {app_id}"
        )
        raw_exes = [str(exe) for exe in (quest.get("executables") or []) if exe]
        if not raw_exes:
            preferred = str(
                quest.get("process_name") or derive_executable_name(game_name)
            )
            raw_exes = [preferred]
        exec_entries = [
            {"os": "win32", "name": exe, "is_launcher": False} for exe in raw_exes
        ]
        return self.manager.ensure_game_in_library(
            app_id,
            name=game_name,
            icon_hash=quest.get("icon_hash"),
            executables=exec_entries,
        )

    def _finish_tail(self) -> None:
        """Close any lingering finished-quest presence or dummy process."""
        with self._run_lock:
            tail_app = getattr(self, "_tail_app", None)
            tail_via = getattr(self, "_tail_via", None)
            tail_shown = getattr(self, "_tail_activity_shown", False)
            self._tail_app = None
            self._tail_via = None
            self._tail_activity_shown = False
            self._tail_name = ""
        if tail_via == quest_prefs.QUEST_METHOD_DUMMY:
            if tail_app is not None and self.manager.process_mgr.is_running(tail_app):
                self.manager.stop_game(tail_app)
        elif tail_shown:
            self._clear_activity()

    def _check_tail(self, now: float) -> None:
        with self._run_lock:
            has_tail = getattr(self, "_tail_app", None) is not None or getattr(
                self, "_tail_activity_shown", False
            )
            ready_at = self._play_ready_at
            tail_app = getattr(self, "_tail_app", None)
            tail_via = getattr(self, "_tail_via", None)
        if not has_tail:
            return
        if (
            tail_via == quest_prefs.QUEST_METHOD_DUMMY
            and tail_app is not None
            and not self.manager.process_mgr.is_running(tail_app)
        ):
            self._finish_tail()
            with self._run_lock:
                self._play_ready_at = 0.0
            self._changed()
            return
        if now >= ready_at:
            self._finish_tail()
            with self._run_lock:
                self._play_ready_at = 0.0
            self._log("info", "Finished session tail; closed lingering game presence")
            self._changed()

    def _begin_play(
        self,
        quest: dict[str, Any],
        app_id: int,
        force_dummy: bool = False,
    ) -> tuple[bool, str]:
        # Starting a new play quest ends any lingering tail from an earlier one.
        self._finish_tail()

        quest_id = str(quest.get("id"))
        name = str(quest.get("name") or "")
        game_name = str(
            quest.get("activity_name") or quest.get("game_name") or name
        )
        task_key = str(quest.get("task_key") or "")
        executable = str(
            quest.get("process_name") or derive_executable_name(game_name)
        )
        target = int(quest.get("target_seconds") or 0)
        is_manual = bool(quest.get("source") == "catalogue")
        via = (
            quest_prefs.QUEST_METHOD_DUMMY
            if (
                force_dummy
                or is_manual
                or self._quest_method() == quest_prefs.QUEST_METHOD_DUMMY
            )
            else quest_prefs.QUEST_METHOD_HEARTBEAT
        )
        now = time.monotonic()

        if via == quest_prefs.QUEST_METHOD_DUMMY:
            ok, lib_msg = self._ensure_quest_in_library(quest, app_id)
            if not ok:
                return False, lib_msg
            if not self.manager.process_mgr.is_running(app_id):
                ok, start_msg = self.manager.start_game(app_id)
                if not ok:
                    return False, start_msg
            start_progress = (
                0 if is_manual else max(0, int(quest.get("progress_seconds") or 0))
            )
            with self._run_lock:
                self._playing = quest_id
                self._playing_app = app_id
                self._playing_exe = executable
                self._playing_name = name or game_name
                self._playing_reward = self._reward_label(quest)
                self._playing_target = max(0, target)
                self._playing_at = now
                self._playing_task = task_key
                self._playing_via = quest_prefs.QUEST_METHOD_DUMMY
                self._playing_manual = is_manual
                self._playing_start_progress = start_progress
                self._beat_next = now + self._rng.dummy_refresh_delay(
                    DUMMY_REFRESH_SECONDS
                )
                self._beats = 0
                self._idle_beats = 0
                self._last_credited = start_progress
                self._activity_shown = False
            self._track_progress(quest_id, start_progress, target, "play")
            self.invalidate()
            self._start_monitor()
            self._changed()
            self._log(
                "info",
                f"Running {name or game_name!r} with dummy executable {executable}",
            )
            return True, f"Running {name or game_name} via dummy executable"

        try:
            first = self.native.send_heartbeat(
                quest_id, app_id, executable, task_key=task_key or None
            )
        except (DiscordNativeError, OSError) as exc:
            return False, f"Discord would not credit that quest: {exc}"
        activity = False
        if self._mode() == quest_prefs.MODE_ACTIVITY:
            activity = self._show_game(app_id, game_name, executable=executable)
        with self._run_lock:
            self._playing = quest_id
            self._playing_app = app_id
            self._playing_exe = executable
            self._playing_name = name or str(quest.get("game_name") or "")
            self._playing_reward = self._reward_label(quest)
            self._playing_target = max(0, target)
            self._playing_at = now
            self._playing_task = task_key
            self._playing_via = quest_prefs.QUEST_METHOD_HEARTBEAT
            self._playing_manual = False
            self._playing_start_progress = 0
            self._beat_next = now + self._rng.play_beat_delay(PLAY_BEAT_SECONDS)
            self._beats = 1
            self._idle_beats = 0
            self._last_credited = _credited_seconds(first)
            self._activity_shown = activity
        credited = _credited_seconds(first)
        if credited is not None:
            self._track_progress(quest_id, credited, target, "play")
        self.invalidate()
        self._start_monitor()
        self._changed()
        self._log(
            "info",
            (
                f"Showing the play quest {name!r} as playing with heartbeats"
                if activity
                else f"Crediting the play quest {name!r} with heartbeats"
            ),
        )
        note = self._activity_note(app_id) if activity else ""
        return (
            True,
            f"Showing {name} as playing{note}" if activity else f"Crediting {name}",
        )

    def _show_game(
        self, app_id: int, display: str, executable: str = ""
    ) -> bool:
        show = getattr(self.native, "show_game_activity", None)
        if show is not None:
            try:
                sig = inspect.signature(show)
                params = sig.parameters
                if "executable_path" in params or any(
                    p.kind == inspect.Parameter.VAR_KEYWORD
                    for p in params.values()
                ):
                    show(
                        app_id,
                        display,
                        executable_path=executable,
                        pid=self._rng.windows_pid(),
                    )
                else:
                    show(app_id, display)
                return True
            except (DiscordNativeError, OSError) as exc:
                self._log(
                    "warning",
                    f"Could not add the game to Discord's running-game store: {exc}",
                )
        try:
            self._rpc.show(app_id, display)
            return True
        except (RpcError, OSError) as exc:
            self._log("warning", f"Could not show the game as playing: {exc}")
            return False

    def _activity_note(self, app_id: int) -> str:
        state = getattr(self.native, "activity_state", None)
        if state is None:
            return ""
        try:
            values = state(app_id)
        except (DiscordNativeError, OSError, ValueError):
            return ""
        if not isinstance(values, dict) or values.get("shown") is not False:
            return ""
        self._log(
            "warning",
            f"Discord is not holding the playing game for application {app_id}, "
            "so the profile card stays empty",
        )
        return " · Discord did not take the game activity"

    def _check_dummy_play(
        self,
        now: float,
        quest_id: str,
        app_id: int,
        target: int,
        started: float,
        beat_next: float,
        is_manual: bool,
    ) -> None:
        if not self.manager.process_mgr.is_running(app_id):
            self._stop_playing(
                "Dummy process exited, ending the quest run", close=False, tail=False
            )
            return

        if is_manual:
            elapsed = int(max(0.0, now - started))
            self._track_progress(quest_id, elapsed, target, "play")
            if target > 0 and elapsed >= target:
                with self._run_lock:
                    name = self._playing_name
                self._notify_finished(name, None, quest_id)
                self._stop_playing(
                    "Quest timer finished",
                    close=False,
                    tail=True,
                )
            return

        if now - started > PLAY_TIMEOUT_SECONDS:
            self._stop_playing(
                "Stopped the quest session after four hours", close=False, tail=False
            )
            return
        if now < beat_next:
            return
        with self._run_lock:
            self._beat_next = now + self._rng.dummy_refresh_delay(
                DUMMY_REFRESH_SECONDS
            )

        try:
            payload = self._refresh(force=True)
        except (DiscordNativeError, OSError):
            return

        with self._run_lock:
            if self._playing != quest_id:
                return
            name = self._playing_name
            reward = self._playing_reward
            start_progress = getattr(self, "_playing_start_progress", 0)

        raw = next(
            (
                item
                for item in (payload.get("quests") or [])
                if isinstance(item, dict) and str(item.get("id")) == quest_id
            ),
            None,
        )
        if raw is None:
            self._stop_playing(
                "The running quest is gone from Discord", close=False, tail=False
            )
            return
        try:
            raw_target = int(raw.get("target") or target)
            progress = int(raw.get("progress") or 0)
        except (TypeError, ValueError):
            return

        completed = bool(raw.get("completedAt")) or (
            raw_target > 0 and progress >= raw_target
        )
        self._track_progress(quest_id, progress, raw_target, "play")
        if completed:
            self._notify_finished(name, reward, quest_id)
            self._stop_playing(
                "Quest finished, starting the next one", close=False, tail=True
            )
            return
        if self._test_mode() and progress > start_progress:
            self._log(
                "info",
                f"Test mode: Discord credited dummy-process progress for {name!r}, "
                "stopping before the quest finishes",
            )
            self._stop_playing(
                "Test mode: quest left unfinished", close=False, tail=False
            )

    def _check_play(self, now: float) -> None:
        self._check_tail(now)
        with self._run_lock:
            quest_id = self._playing
            app_id = self._playing_app
            executable = self._playing_exe
            task_key = getattr(self, "_playing_task", "")
            target = self._playing_target
            started = self._playing_at
            beat_next = self._beat_next
            playing_via = getattr(
                self, "_playing_via", quest_prefs.QUEST_METHOD_HEARTBEAT
            )
            is_manual = getattr(self, "_playing_manual", False)
        if quest_id is None or app_id is None:
            return
        if playing_via == quest_prefs.QUEST_METHOD_DUMMY:
            self._check_dummy_play(
                now, quest_id, app_id, target, started, beat_next, is_manual
            )
            return
        if now - started > PLAY_TIMEOUT_SECONDS:
            self._stop_playing(
                "Stopped the quest session after four hours", tail=False
            )
            return
        if now < beat_next:
            return
        with self._run_lock:
            self._beat_next = now + self._rng.play_beat_delay(PLAY_BEAT_SECONDS)
        try:
            result = self.native.send_heartbeat(
                quest_id, app_id, executable, task_key=task_key or None
            )
        except (DiscordNativeError, OSError) as exc:
            self._log("warning", f"Could not beat the quest session: {exc}")
            return

        with self._run_lock:
            if self._playing != quest_id:
                return
        completed = bool(result.get("completed"))
        credited = _credited_seconds(result)
        if not completed and credited is not None and target > 0 and credited >= target:
            completed = True
        if credited is not None:
            self._track_progress(quest_id, credited, target, "play")
        with self._run_lock:
            self._beats = getattr(self, "_beats", 0) + 1
            beats = self._beats
            previous = self._last_credited

            if not completed and credited is not None and previous is not None:
                self._idle_beats = (
                    getattr(self, "_idle_beats", 0) + 1 if credited <= previous else 0
                )
            elif completed:
                self._idle_beats = 0
            idle_beats = getattr(self, "_idle_beats", 0)
            if credited is not None:
                self._last_credited = credited
            name = self._playing_name

        if completed:
            with self._run_lock:
                reward = self._playing_reward
            self._notify_finished(name, reward, quest_id)
            self._stop_playing(
                "Quest finished, starting the next one", close=False, tail=True
            )
            return

        if idle_beats >= PLAY_STALL_BEATS:
            self._log(
                "warning",
                f"Discord stopped crediting {name!r} after {beats} beat(s); "
                "stopping the run instead of waiting out the timeout",
            )
            self._stop_playing(
                "Discord is not crediting this quest", close=True, tail=False
            )
            return

        if self._test_mode() and beats >= TEST_MODE_BEATS:
            self._log(
                "info",
                f"Test mode: collected {beats} credited beat(s) for {name!r}, "
                "stopping before the quest finishes",
            )
            self._stop_playing(
                "Test mode: quest left unfinished", close=True, tail=False
            )

    def _hide_activity(self) -> None:
        with self._run_lock:
            self._activity_shown = False
        self._clear_activity()

    def _clear_activity(self) -> None:
        clear = getattr(self.native, "clear_game_activity", None)
        if clear is not None:
            try:
                clear()
            except (DiscordNativeError, OSError) as exc:
                self._log("warning", f"Could not withdraw the running game: {exc}")
        try:
            self._rpc.hide()
        except OSError as exc:
            self._log("warning", f"Could not clear the playing activity: {exc}")

    def _stop_playing(
        self, message: str, close: bool = True, tail: bool = True
    ) -> None:
        with self._run_lock:
            quest_id = self._playing
            app_id = self._playing_app
            executable = self._playing_exe
            playing_name = self._playing_name
            playing_via = getattr(
                self, "_playing_via", quest_prefs.QUEST_METHOD_HEARTBEAT
            )
            is_manual = getattr(self, "_playing_manual", False)
            if quest_id is None:
                return
            shown = self._activity_shown
            self._playing = None
            self._playing_app = None
            self._playing_exe = ""
            self._playing_name = ""
            self._playing_reward = None
            self._playing_target = 0
            self._playing_at = 0.0
            self._playing_task = ""
            self._playing_via = quest_prefs.QUEST_METHOD_HEARTBEAT
            self._playing_manual = False
            self._playing_start_progress = 0
            self._beat_next = 0.0
            self._beats = 0
            self._idle_beats = 0
            self._last_credited = None
            self._activity_shown = False
            if is_manual and quest_id not in self._queue:
                self._manual_quests.pop(quest_id, None)
        self._forget_progress(quest_id)

        tail_minutes = int(self.prefs().get(quest_prefs.PLAY_SESSION_TAIL_MIN) or 0)
        tail_seconds = (
            self._rng.play_tail_seconds(tail_minutes)
            if tail and tail_minutes > 0
            else 0.0
        )

        # Keep the finished game's presence (Direct Discord) or dummy process
        # (Game simulator) alive during the randomized tail window with zero
        # extra heartbeats, so sessions do not end on the exact target tick.
        if tail_seconds > 0.0:
            with self._run_lock:
                self._tail_app = app_id
                self._tail_via = playing_via
                self._tail_activity_shown = shown
                self._tail_name = playing_name
                self._play_ready_at = time.monotonic() + tail_seconds
            self._log(
                "info",
                f"{message}; holding game presence for {tail_seconds:.2f}s tail",
            )
        else:
            if playing_via == quest_prefs.QUEST_METHOD_DUMMY:
                if app_id is not None and self.manager.process_mgr.is_running(app_id):
                    self.manager.stop_game(app_id)
            else:
                if shown:
                    self._clear_activity()
                if close and app_id is not None:
                    try:
                        self.native.send_heartbeat(
                            quest_id, app_id, executable, terminal=True
                        )
                    except (DiscordNativeError, OSError) as exc:
                        self._log(
                            "warning", f"Could not close the quest session: {exc}"
                        )
            with self._run_lock:
                self._play_ready_at = 0.0
            self._log("info", message)

        self.invalidate()
        self._changed()
        self._pump()
