import json
import tempfile
import time
from pathlib import Path

import pytest

from launcher.discord_native import DiscordNativeError
from launcher.quests import (
    EMPTY_CACHE_TTL_SECONDS,
    PLAY_MAX_ATTEMPTS,
    PLAY_STALL_BEATS,
    PLAY_TIMEOUT_SECONDS,
    TEST_MODE_BEATS,
    TEST_MODE_VIDEO_POSTS,
    WATCH_TIMEOUT_SECONDS,
    QuestService,
    derive_executable_name,
)
from launcher.rpc_activity import RpcError


class FakeNative:
    def __init__(self, payload=None, state=None, error=None):
        self.payload = payload
        self.state = state or {
            "installed": True,
            "running": True,
            "connected": True,
            "debug_port": 9222,
            "hint": "Connected",
        }
        self.error = error
        self.reads = 0
        self.starts = 0
        self.restarts = 0
        self.plain_restarts = 0
        self.accepted = []
        self.progress_posts = []
        self.heartbeats = []
        self.claims = []
        self.claim_error = None
        self.claim_result = None
        self.accept_error = None
        self.credited = {}
        self.heartbeat_error = None
        self.games = []
        self.game_clears = 0
        self.game_error = None
        self.activity = {"shown": True}

    def status(self):
        return dict(self.state)

    def read_quests(self):
        self.reads += 1
        if self.error:
            raise self.error
        return self.payload

    def endpoint_port(self):
        return 9222

    def start(self):
        self.starts += 1
        return True, "Started"

    def restart(self):
        self.restarts += 1
        return True, "Restarted"

    def restart_without_endpoint(self):
        self.plain_restarts += 1
        return True, "Restarted without the endpoint"

    def accept_quest(self, quest_id):
        self.accepted.append(str(quest_id))
        if self.accept_error:
            raise self.accept_error
        return {"ok": True, "status": 200, "enrolled": True, "completed": False}

    def send_video_progress(self, quest_id, timestamp, task_key=None):
        self.progress_posts.append((str(quest_id), timestamp))
        self.video_task_keys = getattr(self, "video_task_keys", [])
        self.video_task_keys.append(task_key)
        return {"ok": True, "status": 200, "completed": False, "progress": None}

    def send_heartbeat(
        self, quest_id, application_id, executable_path, terminal=False, task_key=None
    ):
        if self.heartbeat_error:
            raise self.heartbeat_error
        quest_id = str(quest_id)
        self.heartbeats.append((quest_id, str(application_id), str(executable_path), bool(terminal)))
        self.heartbeat_keys = getattr(self, "heartbeat_keys", [])
        self.heartbeat_keys.append(task_key)
        return {
            "ok": True,
            "status": 200,
            "completed": False,
            "credited": self.credited.get(quest_id),
        }

    def show_game_activity(self, application_id, name):
        if self.game_error:
            raise self.game_error
        self.games.append((int(application_id), str(name)))
        return {"ok": True, "pid": 40000}

    def clear_game_activity(self):
        self.game_clears += 1

    def activity_state(self, application_id):
        return self.activity

    def claim_quest_reward(self, quest_id):
        self.claims.append(str(quest_id))
        if self.claim_error:
            raise self.claim_error
        return self.claim_result or {
            "ok": True,
            "status": 200,
            "enrolled": True,
            "completed": True,
        }


def quest(
    quest_id="1",
    app_id="100",
    name="Test Quest",
    game="Test Game",
    target=900,
    progress=0,
    completed=False,
    claimed=False,
    expires="2999-01-01T00:00:00+00:00",
    orbs=700,
    kind="play",
    enrolled=True,
    video=None,
):
    return {
        "id": quest_id,
        "kind": kind,
        "taskKey": "PLAY_ON_DESKTOP" if kind == "play" else kind.upper(),
        "name": name,
        "gameName": game,
        "publisher": "Pub",
        "applicationId": app_id,
        "taskKeys": ["PLAY_ON_DESKTOP", "PLAY_ON_XBOX"],
        "target": target,
        "progress": progress,
        "enrolledAt": "2026-01-01T00:00:00+00:00" if enrolled else None,
        "completedAt": "2026-01-01T00:00:00+00:00" if completed else None,
        "claimedAt": "2026-01-01T00:00:00+00:00" if claimed else None,
        "expiresAt": expires,
        "tile": "quests/1/tile.png",
        "hero": "PLACEHOLDER",
        "logotype": None,
        "video": video,
        "accent": "#5865F2",
        "rewardName": f"{orbs} Orbs",
        "rewardOrbs": orbs,
    }


def payload(*quests, total=None):
    return {
        "ok": True,
        "quests": list(quests),
        "questCount": total if total is not None else len(quests),
        "account": {"id": "42", "username": "tester"},
        "suspendedUntil": None,
        "enrollmentBlockedUntil": None,
    }


@pytest.fixture
def cached_game(database):
    database.save_games(
        [
            {
                "id": 100,
                "name": "Test Game",
                "aliases": [],
                "executables": [
                    {"name": "testgame.exe", "os": "win32", "is_launcher": False},
                    {"name": "testgame_launcher.exe", "os": "win32", "is_launcher": True},
                    {"name": "testgame", "os": "darwin", "is_launcher": False},
                ],
                "icon_hash": "abc123",
                "themes": [],
                "isPublished": True,
            }
        ]
    )
    return database


def make_service(game_manager, native, ttl=20.0, prefs_path=None, rpc=None, notifier=None):
    if prefs_path is None:
        prefs_path = Path(tempfile.mkdtemp(prefix="dcgl-prefs-")) / "settings.json"
    service = QuestService(
        game_manager,
        native=native,
        ttl=ttl,
        prefs_path=prefs_path,
        monitor=False,
        activity=rpc or FakeRpc(),
        notifier=notifier,
    )
    return service


class FakeRpc:
    def __init__(self):
        self.shows = []
        self.hides = 0
        self.show_error = None

    def show(self, application_id, name):
        if self.show_error:
            raise self.show_error
        self.shows.append((int(application_id), str(name)))

    def hide(self):
        self.hides += 1


@pytest.fixture(autouse=True)
def silent_runs(monkeypatch):
    from launcher import prefs as quest_prefs

    monkeypatch.setitem(quest_prefs.DEFAULTS, "run_mode", quest_prefs.MODE_SILENT)


@pytest.mark.parametrize(
    "name,expected",
    [
        ("Risk of Rain 2", "RiskofRain2.exe"),
        ("War Thunder", "WarThunder.exe"),
        ("", "game.exe"),
        ("!!!", "game.exe"),
    ],
)
def test_derive_executable_name(name, expected):
    assert derive_executable_name(name) == expected


def test_list_quests_when_discord_is_not_running(game_manager):
    native = FakeNative(
        state={"installed": True, "running": False, "connected": False, "hint": "Open Discord"}
    )
    listing = make_service(game_manager, native).list_quests()
    assert listing["connected"] is False
    assert listing["quests"] == []
    assert listing["error"] is None
    assert native.reads == 0


def test_list_quests_when_read_fails(game_manager):
    native = FakeNative(error=DiscordNativeError("QuestStore was not found"))
    listing = make_service(game_manager, native).list_quests()
    assert listing["connected"] is False
    assert listing["quests"] == []
    assert "QuestStore" in listing["error"]


def test_list_quests_decorates_cached_game(game_manager, cached_game):
    native = FakeNative(payload=payload(quest()))
    listing = make_service(game_manager, native).list_quests()

    assert listing["connected"] is True
    assert listing["account"] == {"id": "42", "username": "tester"}
    entry = listing["quests"][0]
    assert entry["application_id"] == "100"
    assert entry["icon_hash"] == "abc123"
    assert entry["executables"][0] == "testgame.exe"
    assert entry["process_name"] == "testgame.exe"
    assert entry["state"] == "ready"
    assert entry["in_library"] is False
    assert entry["tile_url"] == "https://cdn.discordapp.com/quests/1/tile.png"
    assert entry["hero_url"] is None
    assert entry["reward"] == {
        "label": "700 Orbs",
        "labels": [],
        "orbs": 700,
        "premium_orbs": None,
        "avatar_decoration": False,
        "in_game": False,
    }
    assert entry["target_seconds"] == 900
    assert 0.0 <= entry["progress"] <= 1.0


def test_list_quests_falls_back_when_game_is_not_cached(game_manager):
    native = FakeNative(payload=payload(quest(app_id="999", game="Unseen Game")))
    entry = make_service(game_manager, native).list_quests()["quests"][0]
    assert entry["executables"] == ["UnseenGame.exe"]
    assert entry["icon_hash"] is None


def test_states_completed_expired_ready_and_order(game_manager, cached_game):
    native = FakeNative(
        payload=payload(
            quest("1", name="Done", completed=True),
            quest("2", name="Gone", expires="2000-01-01T00:00:00+00:00"),
            quest("3", name="Live"),
        )
    )
    listing = make_service(game_manager, native).list_quests()
    by_name = {q["name"]: q for q in listing["quests"]}
    assert by_name["Done"]["state"] == "completed"
    assert by_name["Gone"]["state"] == "expired"
    assert by_name["Live"]["state"] == "ready"
    assert [q["name"] for q in listing["quests"]] == ["Live", "Gone", "Done"]


def test_progress_counts_as_completed(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(progress=900, target=900)))
    entry = make_service(game_manager, native).list_quests()["quests"][0]
    assert entry["state"] == "completed"
    assert entry["progress"] == 1.0


def test_missing_application_id_is_unresolved(game_manager):
    native = FakeNative(payload=payload(quest(app_id=None)))
    entry = make_service(game_manager, native).list_quests()["quests"][0]
    assert entry["application_id"] is None
    assert entry["state"] == "unresolved"


def test_list_quests_is_cached_and_invalidated(game_manager, cached_game):
    native = FakeNative(payload=payload(quest()))
    service = make_service(game_manager, native, ttl=60.0)
    service.list_quests()
    service.list_quests()
    assert native.reads == 1

    service.invalidate()
    service.list_quests()
    assert native.reads == 2


def test_force_refresh_bypasses_cache(game_manager, cached_game):
    native = FakeNative(payload=payload(quest()))
    service = make_service(game_manager, native, ttl=60.0)
    service.list_quests()
    service.list_quests(force=True)
    assert native.reads == 2


def test_library_membership_is_reported(game_manager, cached_game):
    game_manager.add_to_library(100)
    native = FakeNative(payload=payload(quest()))
    entry = make_service(game_manager, native).list_quests()["quests"][0]
    assert entry["in_library"] is True


def test_start_quest_rejects_completed(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(completed=True)))
    ok, message = make_service(game_manager, native).start_quest("1")
    assert ok is False
    assert "already complete" in message


def test_start_quest_rejects_unknown_id(game_manager, cached_game):
    native = FakeNative(payload=payload(quest()))
    ok, message = make_service(game_manager, native).start_quest("does-not-exist")
    assert ok is False
    assert "no longer" in message


def test_start_quest_rejects_missing_application_id(game_manager):
    native = FakeNative(payload=payload(quest(app_id=None)))
    ok, message = make_service(game_manager, native).start_quest("1")
    assert ok is False
    assert "application id" in message


def test_start_quest_credits_with_heartbeats(game_manager, cached_game):
    native = FakeNative(payload=payload(quest()))
    service = make_service(game_manager, native)

    ok, message = service.start_quest("1")

    assert ok is True
    assert message == "Crediting Test Quest"
    assert service._playing == "1"
    assert native.heartbeats == [("1", "100", "testgame.exe", False)]
    assert game_manager.db.get_library_ids() == set()


def test_start_quest_works_without_a_cached_game(game_manager):
    native = FakeNative(payload=payload(quest(app_id="777", game="Fresh Game")))

    ok, _message = make_service(game_manager, native).start_quest("1")

    assert ok is True
    assert native.heartbeats[0][1] == "777"
    assert native.heartbeats[0][2] == "FreshGame.exe"
    assert game_manager.db.get_game(777) is None


def test_stop_quest_posts_a_terminal_beat(game_manager, cached_game):
    native = FakeNative(payload=payload(quest()))
    service = make_service(game_manager, native)
    service.start_quest("1")

    ok, message = service.stop_quest("1")

    assert ok is True
    assert message == "Stopped the quest session"
    assert service._playing is None
    assert native.heartbeats[-1] == ("1", "100", "testgame.exe", True)


def test_stop_quest_without_a_session(game_manager, cached_game):
    native = FakeNative(payload=payload(quest()))

    ok, message = make_service(game_manager, native).stop_quest("1")

    assert ok is False
    assert message == "That quest is not running"


def test_running_quest_row_offers_stop(game_manager, cached_game):
    native = FakeNative(payload=payload(quest()))
    service = make_service(game_manager, native)
    service.start_quest("1")

    entry = service.list_quests()["quests"][0]

    assert entry["state"] == "running"
    assert entry["action"] == "stop"
    assert entry["queued"] is False


def test_play_quest_states_its_action(game_manager, cached_game):
    native = FakeNative(payload=payload(quest()))
    entry = make_service(game_manager, native).list_quests()["quests"][0]
    assert entry["kind"] == "play"
    assert entry["enrolled"] is True
    assert entry["action"] == "run"


def test_unaccepted_play_quest_is_accepted_before_it_runs(
    game_manager, cached_game, monkeypatch
):
    native = FakeNative(payload=payload(quest(enrolled=False)))
    entry = make_service(game_manager, native).list_quests()["quests"][0]
    assert entry["action"] == "run"
    assert entry["enrolled"] is False

    ok, _message = make_service(game_manager, native).start_quest("1")
    assert ok is True
    assert native.accepted == ["1"]


def test_watch_quest_has_no_game_to_run(game_manager):
    native = FakeNative(
        payload=payload(
            quest(kind="watch", app_id=None, video={"url": "quests/1/v.mp4", "thumbnail": "quests/1/t.jpg"})
        )
    )
    entry = make_service(game_manager, native).list_quests()["quests"][0]
    assert entry["kind"] == "watch"
    assert entry["action"] == "open"
    assert entry["video_url"] == "https://cdn.discordapp.com/quests/1/v.mp4"
    assert entry["video_thumbnail"] == "https://cdn.discordapp.com/quests/1/t.jpg"
    assert entry["executables"] == []

    ok, message = make_service(game_manager, native).start_quest("1")
    assert ok is False
    assert "not completed by playing" in message


def test_mobile_watch_quest_is_credited_from_here(game_manager):
    native = FakeNative(
        payload=payload(quest(kind="watch_mobile", app_id=None, target=60))
    )
    service = make_service(game_manager, native)
    entry = service.list_quests()["quests"][0]
    assert entry["kind"] == "watch_mobile"
    assert entry["action"] == "open"

    ok, _message = service.start_queue(["1"])
    assert ok is True
    assert service._watching == "1"


def test_play_quests_sort_before_watch_quests(game_manager):
    native = FakeNative(
        payload=payload(
            quest("1", name="A watch", kind="watch", app_id=None),
            quest("2", name="B play"),
        )
    )
    names = [q["name"] for q in make_service(game_manager, native).list_quests()["quests"]]
    assert names == ["B play", "A watch"]


def test_payload_counter_is_passed_through(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(), total=81))
    listing = make_service(game_manager, native).list_quests()
    assert listing["total_quests"] == 81


def test_listing_includes_orbs_and_default_prefs(game_manager, cached_game, tmp_path):
    data = payload(quest())
    data["orbs"] = 67080
    native = FakeNative(payload=data)
    listing = make_service(game_manager, native, prefs_path=tmp_path / "s.json").list_quests()
    assert listing["orbs"] == 67080
    assert listing["prefs"] == {
        "play_session_tail_min": 2,
        "run_mode": "silent",
        "quest_method": "heartbeat",
        "test_mode": False,
    }


def test_an_empty_quest_list_is_cached_briefly(game_manager, cached_game):
    native = FakeNative(payload=payload())
    service = make_service(game_manager, native, ttl=60.0)

    assert service.list_quests()["quests"] == []
    assert native.reads == 1
    assert service.list_quests()["quests"] == []
    assert native.reads == 1

    service._fetched_at -= EMPTY_CACHE_TTL_SECONDS + 1.0
    service.list_quests()
    assert native.reads == 2


def test_a_claimed_reward_stays_claimed_until_the_client_catches_up(
    game_manager, cached_game
):
    data = payload(quest(target=900, progress=900, completed=True, orbs=700))
    data["orbs"] = 500
    native = FakeNative(payload=data)
    service = make_service(game_manager, native)
    service.list_quests()

    ok, _message, _needs = service.claim_reward("1")
    assert ok is True

    listing = service.list_quests(force=True)
    entry = listing["quests"][0]
    assert entry["claimed"] is True
    assert entry["action"] == "done"
    assert listing["orbs"] == 1200

    native.payload["quests"][0]["claimedAt"] = "2026-01-02T00:00:00+00:00"
    native.payload["orbs"] = 1200
    listing = service.list_quests(force=True)
    assert listing["orbs"] == 1200
    assert listing["quests"][0]["claimed"] is True


def test_prefs_round_trip(game_manager, tmp_path):
    path = tmp_path / "s.json"
    service = make_service(game_manager, FakeNative(), prefs_path=path)
    assert service.update_prefs({"play_session_tail_min": 5}) == {
        "play_session_tail_min": 5,
        "run_mode": "silent",
        "quest_method": "heartbeat",
        "test_mode": False,
    }
    assert make_service(game_manager, FakeNative(), prefs_path=path).prefs() == {
        "play_session_tail_min": 5,
        "run_mode": "silent",
        "quest_method": "heartbeat",
        "test_mode": False,
    }


def test_prefs_reject_out_of_range_tail(game_manager, tmp_path):
    service = make_service(game_manager, FakeNative(), prefs_path=tmp_path / "s.json")
    assert service.update_prefs({"play_session_tail_min": 900}) == {
        "play_session_tail_min": 30,
        "run_mode": "silent",
        "quest_method": "heartbeat",
        "test_mode": False,
    }
    assert service.update_prefs({"play_session_tail_min": -3}) == {
        "play_session_tail_min": 0,
        "run_mode": "silent",
        "quest_method": "heartbeat",
        "test_mode": False,
    }
    assert service.update_prefs({"play_session_tail_min": "soon"}) == {
        "play_session_tail_min": 0,
        "run_mode": "silent",
        "quest_method": "heartbeat",
        "test_mode": False,
    }


def test_monitor_beats_the_session(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(target=900)))
    service = make_service(game_manager, native)
    service.start_quest("1")

    service._monitor_tick(service._beat_next + 0.1)

    assert len(native.heartbeats) == 2
    assert native.heartbeats[-1][3] is False


def test_heartbeat_carries_the_quest_task_key(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(target=900)))
    service = make_service(game_manager, native)
    service.start_quest("1")

    assert native.heartbeat_keys[0] == "PLAY_ON_DESKTOP"


def test_test_mode_stops_the_run_before_the_target(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(target=900)))
    service = make_service(game_manager, native)
    service.update_prefs({"test_mode": True})
    service.start_quest("1")

    service._monitor_tick(service._beat_next + 0.1)

    assert service._playing is None
    assert len(native.heartbeats) == TEST_MODE_BEATS + 1

    entry = service.list_quests()["quests"][0]
    assert entry["state"] != "completed"
    assert entry["action"] == "run"


def test_a_quest_discord_never_credits_is_stopped(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(target=900)))
    native.credited["1"] = 0
    service = make_service(game_manager, native)
    service.start_quest("1")

    for _ in range(PLAY_STALL_BEATS):
        service._monitor_tick(service._beat_next + 0.1)

    assert service._playing is None


def test_live_progress_is_pushed_and_merged_into_the_list(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(target=900)))
    native.credited["1"] = 40
    service = make_service(game_manager, native)
    pushed = []
    service.on_progress = pushed.append
    service.start_quest("1")

    service._push_progress(time.monotonic())

    assert pushed and pushed[0]["quest_id"] == "1"
    assert pushed[0]["credited"] >= 40
    entry = service.list_quests()["quests"][0]
    assert entry["progress_seconds"] >= 40
    assert entry["progress"] > 0


def test_a_video_quest_resumes_from_its_saved_progress(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("2", kind="watch", target=120, progress=45)))
    service = make_service(game_manager, native)
    service.start_queue(["2"])

    service._monitor_tick(service._watch_next + 0.1)

    assert native.progress_posts
    assert native.progress_posts[0][1] >= 45


def test_test_mode_stops_a_video_after_its_posts(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("2", kind="watch", target=600)))
    service = make_service(game_manager, native)
    service.update_prefs({"test_mode": True})
    service.start_queue(["2"])

    for _ in range(TEST_MODE_VIDEO_POSTS):
        service._monitor_tick(service._watch_next + 0.1)

    assert service._watching is None
    assert len(native.progress_posts) == TEST_MODE_VIDEO_POSTS


def test_an_unaccepted_video_quest_is_dropped_instead_of_watched(
    game_manager, cached_game
):
    native = FakeNative(payload=payload(quest("2", kind="watch", target=60, enrolled=False)))
    native.accept_error = DiscordNativeError("Discord refused the enrolment")
    service = make_service(game_manager, native)

    service.start_queue(["2"])

    assert service._watching is None
    assert service._queue == []
    assert "2" in service._skipped


def test_monitor_stops_a_quest_discord_reports_finished(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(target=100)))
    service = make_service(game_manager, native)
    service.start_quest("1")
    native.credited["1"] = 100

    service._monitor_tick(service._beat_next + 0.1)

    assert service._playing is None


def test_monitor_keeps_going_after_a_failed_beat(game_manager, cached_game):
    native = FakeNative(payload=payload(quest()))
    service = make_service(game_manager, native)
    service.start_quest("1")
    native.heartbeat_error = DiscordNativeError("socket closed")

    service._monitor_tick(service._beat_next + 0.1)

    assert service._playing == "1"


def test_monitor_stops_after_the_timeout(game_manager, cached_game):
    native = FakeNative(payload=payload(quest()))
    service = make_service(game_manager, native)
    service.start_quest("1")

    service._monitor_tick(service._playing_at + PLAY_TIMEOUT_SECONDS + 1.0)

    assert service._playing is None


def test_a_finished_quest_waits_for_the_tail_before_the_next(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("1", target=100), quest("2", app_id="200")))
    service = make_service(game_manager, native)
    service.start_queue(["1", "2"])
    assert service._playing == "1"
    assert service._queue == ["2"]

    native.credited["1"] = 100
    service._monitor_tick(service._beat_next + 0.1)

    remaining = service._play_ready_at - time.monotonic()
    assert 9.0 <= remaining <= 120.0
    assert service._queue == ["2"]

    service._play_ready_at = 0.0
    service._pump()

    assert service._playing == "2"


def test_a_zero_tail_starts_the_next_quest_at_once(game_manager, cached_game, tmp_path):
    path = tmp_path / "s.json"
    native = FakeNative(payload=payload(quest("1", target=100), quest("2", app_id="200")))
    service = make_service(game_manager, native, prefs_path=path)
    service.update_prefs({"play_session_tail_min": 0})
    service.start_queue(["1", "2"])

    native.credited["1"] = 100
    service._monitor_tick(service._beat_next + 0.1)

    assert service._playing == "2"


def activity_service(game_manager, native, tmp_path, show_error=None):
    path = tmp_path / "activity.json"
    path.write_text(
        json.dumps({"run_mode": "activity", "play_session_tail_min": 0}), encoding="utf-8"
    )
    rpc = FakeRpc()
    rpc.show_error = show_error
    return make_service(game_manager, native, prefs_path=path, rpc=rpc)


def test_activity_mode_adds_the_game_to_the_store_and_still_posts_a_heartbeat(
    game_manager, cached_game, tmp_path
):
    native = FakeNative(payload=payload(quest()))
    service = activity_service(game_manager, native, tmp_path)

    ok, message = service.start_quest("1")

    assert ok is True
    assert message == "Showing Test Quest as playing"
    assert native.games == [(100, "Test Game")]
    assert service._rpc.shows == []
    assert service._playing_name == "Test Quest"
    assert len(native.heartbeats) == 1
    assert native.heartbeats[0][:3] == ("1", "100", "testgame.exe")
    assert service._playing == "1"
    assert service._activity_shown is True


def test_the_game_pipe_covers_a_client_without_the_store(
    game_manager, cached_game, tmp_path
):
    native = FakeNative(payload=payload(quest()))
    native.show_game_activity = None
    service = activity_service(game_manager, native, tmp_path)

    ok, message = service.start_quest("1")

    assert ok is True
    assert message == "Showing Test Quest as playing"
    assert native.games == []
    assert service._rpc.shows == [(100, "Test Game")]


def test_a_game_the_client_did_not_take_is_named(
    game_manager, cached_game, tmp_path
):
    native = FakeNative(payload=payload(quest()))
    native.activity = {"shown": False}
    service = activity_service(game_manager, native, tmp_path)

    ok, message = service.start_quest("1")

    assert ok is True
    assert "Discord did not take the game activity" in message
    assert native.games == [(100, "Test Game")]


def test_an_activity_state_that_fails_keeps_the_message_plain(
    game_manager, cached_game, tmp_path
):
    native = FakeNative(payload=payload(quest()))

    def broken(application_id):
        raise DiscordNativeError("Discord did not answer")

    native.activity_state = broken
    service = activity_service(game_manager, native, tmp_path)

    ok, message = service.start_quest("1")

    assert ok is True
    assert message == "Showing Test Quest as playing"


def test_activity_mode_withdraws_the_game_on_stop(
    game_manager, cached_game, tmp_path
):
    native = FakeNative(payload=payload(quest()))
    service = activity_service(game_manager, native, tmp_path)
    service.start_quest("1")

    ok, message = service.stop_quest("1")

    assert ok is True
    assert message == "Stopped the quest session"
    assert service._rpc.hides == 1
    assert native.game_clears == 1
    assert native.heartbeats[-1][3] is True
    assert service._playing is None
    assert service._activity_shown is False


def test_activity_mode_falls_back_to_private_when_both_paths_refuse(
    game_manager, cached_game, tmp_path
):
    native = FakeNative(payload=payload(quest()))
    native.game_error = DiscordNativeError("Discord's running-game store was not found")
    service = activity_service(
        game_manager,
        native,
        tmp_path,
        show_error=RpcError("Discord is not listening for game activity"),
    )

    ok, message = service.start_quest("1")

    assert ok is True
    assert message == "Crediting Test Quest"
    assert native.games == []
    assert service._rpc.shows == []
    assert len(native.heartbeats) == 1
    assert service._activity_shown is False


def test_activity_mode_withdraws_the_game_when_the_quest_finishes(
    game_manager, cached_game, tmp_path
):
    native = FakeNative(payload=payload(quest(target=900)))
    service = activity_service(game_manager, native, tmp_path)
    service.start_quest("1")
    native.credited["1"] = 900

    service._monitor_tick(service._beat_next + 0.1)

    assert service._rpc.hides == 1
    assert native.game_clears == 1
    assert service._playing is None
    assert all(beat[3] is False for beat in native.heartbeats)


def test_activity_mode_withdraws_the_game_on_shutdown(
    game_manager, cached_game, tmp_path
):
    native = FakeNative(payload=payload(quest()))
    service = activity_service(game_manager, native, tmp_path)
    service.start_quest("1")

    service.shutdown()

    assert service._rpc.hides == 1
    assert native.game_clears == 1
    assert native.heartbeats[-1][3] is True


def test_private_mode_never_touches_the_activity_store(
    game_manager, cached_game, tmp_path
):
    path = tmp_path / "private.json"
    path.write_text(
        json.dumps({"run_mode": "silent", "play_session_tail_min": 0}), encoding="utf-8"
    )
    native = FakeNative(payload=payload(quest()))
    service = make_service(game_manager, native, prefs_path=path)

    ok, message = service.start_quest("1")
    service.stop_quest("1")

    assert ok is True
    assert message == "Crediting Test Quest"
    assert native.games == []
    assert service._rpc.shows == []
    assert service._rpc.hides == 0


def test_start_queue_runs_the_first_quest(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("1"), quest("2", app_id="200")))
    service = make_service(game_manager, native)

    ok, message = service.start_queue(["1", "2"])

    assert ok is True
    assert "Queued 2" in message
    assert service._playing == "1"
    assert service._queue == ["2"]


def test_queue_starts_the_next_after_a_manual_stop(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("1"), quest("2", app_id="200")))
    service = make_service(game_manager, native)
    service.start_queue(["1", "2"])

    service.stop_quest("1")

    assert service._playing == "2"
    assert service._queue == []


def test_queue_skips_quests_that_cannot_run(game_manager, cached_game):
    native = FakeNative(
        payload=payload(
            quest("1", name="Done", completed=True),
            quest("2", name="Live"),
            quest("3", name="Watch", kind="watch", app_id=None, target=60),
            quest("4", name="Gone", expires="2000-01-01T00:00:00+00:00"),
        )
    )
    service = make_service(game_manager, native)

    ok, message = service.start_queue(["1", "2", "3", "4"])

    assert ok is True
    assert "skipped 2" in message
    assert service._playing == "2"
    assert service._watching == "3"
    assert service._queue == []


def test_queue_rejects_a_selection_it_cannot_run(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(completed=True)))

    ok, message = make_service(game_manager, native).start_queue(["1"])

    assert ok is False
    assert "None of the selected" in message


def test_queue_rejects_an_empty_selection(game_manager):
    ok, message = make_service(game_manager, FakeNative()).start_queue([])
    assert ok is False
    assert message == "Select at least one quest"


def test_clear_queue(game_manager, cached_game):
    native = FakeNative(
        payload=payload(quest("1"), quest("2", app_id="200"), quest("3", app_id="300"))
    )
    service = make_service(game_manager, native)
    service.start_queue(["1", "2", "3"])
    assert service._queue == ["2", "3"]

    assert service.clear_queue() == 2
    assert service._queue == []


def test_reorder_queue_puts_the_given_order_first(game_manager, cached_game):
    native = FakeNative(
        payload=payload(quest("1"), quest("2", app_id="200"), quest("3", app_id="300"))
    )
    service = make_service(game_manager, native)
    service.start_queue(["1", "2", "3"])

    ok, message = service.reorder_queue(["3", "2"])

    assert ok is True
    assert message == "Queue reordered"
    assert service._queue == ["3", "2"]


def test_reorder_queue_keeps_unlisted_ids_at_the_end(game_manager, cached_game):
    native = FakeNative(
        payload=payload(quest("1"), quest("2", app_id="200"), quest("3", app_id="300"))
    )
    service = make_service(game_manager, native)
    service.start_queue(["1", "2", "3"])

    ok, _message = service.reorder_queue(["3"])

    assert ok is True
    assert service._queue == ["3", "2"]


def test_reorder_queue_rejects_unknown_ids(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("1"), quest("2", app_id="200")))
    service = make_service(game_manager, native)
    service.start_queue(["1", "2"])

    ok, message = service.reorder_queue(["does-not-exist"])

    assert ok is False
    assert message == "No queued quest in that order"
    assert service._queue == ["2"]


def test_reorder_an_empty_queue(game_manager):
    ok, message = make_service(game_manager, FakeNative()).reorder_queue(["1"])
    assert ok is False
    assert message == "The queue is empty"


def test_drop_queue_item_leaves_the_rest(game_manager, cached_game):
    native = FakeNative(
        payload=payload(quest("1"), quest("2", app_id="200"), quest("3", app_id="300"))
    )
    service = make_service(game_manager, native)
    service.start_queue(["1", "2", "3"])

    ok, message = service.drop_queue_item("2")

    assert ok is True
    assert message == "Removed it from the queue, 1 left"
    assert service._queue == ["3"]


def test_drop_queue_item_rejects_a_quest_that_is_not_waiting(game_manager):
    ok, _message = make_service(game_manager, FakeNative()).drop_queue_item("1")
    assert ok is False


def test_failed_start_rotates_to_the_back_of_the_queue(
    game_manager, cached_game, monkeypatch
):
    native = FakeNative(payload=payload(quest("1"), quest("2", app_id="200")))
    service = make_service(game_manager, native)
    calls = []

    def refuse(quest_id):
        calls.append(quest_id)
        return False, "Discord would not credit that quest"

    monkeypatch.setattr(service, "start_quest", refuse)

    ok, _message = service.start_queue(["1", "2"])
    assert ok is True

    assert calls == ["1"]
    assert service._queue == ["2", "1"]
    assert service._retry_at["1"] > 0

    service._monitor_tick(time.monotonic() + 1.0)
    assert calls == ["1", "2"]


def test_a_quest_that_keeps_failing_is_dropped(
    game_manager, cached_game, monkeypatch
):
    native = FakeNative(payload=payload(quest("1")))
    service = make_service(game_manager, native)

    def refuse(quest_id):
        return False, "Discord would not credit that quest"

    monkeypatch.setattr(service, "start_quest", refuse)
    service.start_queue(["1"])

    for _ in range(PLAY_MAX_ATTEMPTS):
        service._retry_at.clear()
        service._monitor_tick(time.monotonic() + 1.0)

    assert service._queue == []
    assert "1" in service._skipped


def test_stop_quest_ends_the_watched_video(game_manager, cached_game):
    native = FakeNative(
        payload=payload(quest("3", name="Watch", kind="watch", app_id=None), quest("1"))
    )
    service = make_service(game_manager, native)
    service.start_queue(["3", "1"])
    assert service._watching == "3"
    assert service._playing == "1"

    ok, message = service.stop_quest("3")

    assert ok is True
    assert message == "Stopped watching the video"
    assert service._watching is None
    assert service._playing == "1"


def test_a_watched_video_row_offers_stop(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("3", kind="watch", app_id=None)))
    service = make_service(game_manager, native)
    service.start_queue(["3"])

    entry = service.list_quests()["quests"][0]

    assert entry["state"] == "running"
    assert entry["action"] == "stop"


def test_video_quest_is_credited_in_the_background(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("3", kind="watch", app_id=None, target=120)))
    service = make_service(game_manager, native)

    ok, _message = service.start_queue(["3"])

    assert ok is True
    assert service._watching == "3"
    assert service._queue == []


def test_watch_posts_video_progress_on_discord_cadence(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("3", kind="watch", app_id=None, target=120)))
    service = make_service(game_manager, native)
    service.start_queue(["3"])
    now = time.monotonic()
    service._watch_last = now - 8.0
    service._watch_next = now

    service._watch_step(now + 0.5)

    assert native.progress_posts
    quest_id, timestamp = native.progress_posts[-1]
    assert quest_id == "3"
    assert 7.0 <= timestamp <= 9.0
    assert service._watch_next > now


def test_skip_watch_moves_on(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("3", kind="watch", app_id=None), quest("1")))
    service = make_service(game_manager, native)
    service.start_queue(["3", "1"])

    ok, message = service.skip_watch()

    assert ok is True
    assert message == "Skipped the video and moved on"
    assert service._watching is None
    assert service._playing == "1"


def test_skip_watch_when_nothing_is_waiting(game_manager):
    ok, _message = make_service(game_manager, FakeNative()).skip_watch()
    assert ok is False


def test_watch_wait_times_out(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("3", kind="watch", app_id=None)))
    service = make_service(game_manager, native)
    service.start_queue(["3"])
    service._watching_at = time.monotonic() - WATCH_TIMEOUT_SECONDS - 1.0

    service._monitor_tick(time.monotonic())

    assert service._watching is None


def test_a_manual_run_while_a_game_is_playing_is_queued(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("1"), quest("2", app_id="200")))
    service = make_service(game_manager, native)
    service.start_queue(["1"])

    ok, message = service.start_quest("2")

    assert ok is True
    assert message == "Queued behind the running quest"
    assert service._playing == "1"
    assert service._queue == ["2"]
    assert {beat[0] for beat in native.heartbeats} == {"1"}


def test_running_the_playing_quest_again_is_a_no_op(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("1")))
    service = make_service(game_manager, native)
    service.start_quest("1")

    ok, message = service.start_quest("1")

    assert ok is True
    assert message == "That quest is already running"
    assert len(native.heartbeats) == 1


def test_shutdown_closes_the_session(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("1")))
    service = make_service(game_manager, native)
    service.start_quest("1")

    service.shutdown()

    assert service._playing is None
    assert native.heartbeats[-1][3] is True


class FakeNotifier:
    def __init__(self):
        self.finished = []

    def quest_finished(self, name, reward=None):
        self.finished.append((name, reward))


def test_a_finished_quest_offers_claim(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(completed=True, progress=900)))
    entry = make_service(game_manager, native).list_quests()["quests"][0]

    assert entry["state"] == "completed"
    assert entry["claimed"] is False
    assert entry["claimable"] is True
    assert entry["action"] == "claim"


def test_a_claimed_quest_reads_done(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(completed=True, claimed=True)))
    entry = make_service(game_manager, native).list_quests()["quests"][0]

    assert entry["claimed"] is True
    assert entry["claimable"] is False
    assert entry["action"] == "done"


def test_claim_reward_claims_through_the_client(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(completed=True, progress=900)))
    service = make_service(game_manager, native)

    ok, message, captcha = service.claim_reward("1")

    assert ok is True
    assert message == "Reward claimed"
    assert captcha is False
    assert native.claims == ["1"]


def test_a_triggered_claim_returns_before_the_captcha(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(completed=True, progress=900)))
    native.claim_result = {"ok": True, "triggered": True, "via": "action"}
    service = make_service(game_manager, native)

    ok, message, action = service.claim_reward("1")

    assert ok is True
    assert action is False
    assert "Claim sent" in message
    assert "captcha" in message.lower()
    assert native.claims == ["1"]


def test_a_captcha_comes_back_as_user_action(game_manager, cached_game):
    from launcher.discord_native import QuestApiError

    native = FakeNative(payload=payload(quest(completed=True, progress=900)))
    native.claim_error = QuestApiError("Captcha required", captcha=True)
    service = make_service(game_manager, native)

    ok, message, captcha = service.claim_reward("1")

    assert ok is False
    assert captcha is True
    assert "captcha" in message.lower()


def test_a_claim_discord_refuses_hands_off_to_the_client(game_manager, cached_game):
    from launcher.discord_native import QuestApiError

    native = FakeNative(payload=payload(quest(completed=True, progress=900)))
    native.claim_error = QuestApiError("Unknown Message", captcha=False)
    service = make_service(game_manager, native)

    ok, message, action = service.claim_reward("1")

    assert ok is False
    assert action is True
    assert "Unknown Message" in message
    assert "Quests page" in message
    assert native.claims == ["1"]


def test_unknown_message_does_not_hand_off_to_the_client(game_manager, cached_game):
    from launcher.discord_native import QuestApiError

    native = FakeNative(payload=payload(quest(completed=True, progress=900)))
    native.claim_error = QuestApiError("Unknown Message", captcha=False, code=10008)
    service = make_service(game_manager, native)

    ok, message, action = service.claim_reward("1")

    assert ok is False
    assert action is False
    assert "10008" in message
    assert "same refusal" in message
    assert native.claims == ["1"]


def test_a_claim_waiting_on_a_captcha_is_not_reopened(game_manager, cached_game):
    from launcher.discord_native import DiscordNativeError

    native = FakeNative(payload=payload(quest(completed=True, progress=900)))
    native.claim_error = DiscordNativeError(
        "Discord did not answer the DevTools call in time"
    )
    service = make_service(game_manager, native)

    ok, message, action = service.claim_reward("1")

    assert ok is False
    assert action is False
    assert "captcha" in message.lower()
    assert native.claims == ["1"]


def test_claim_refuses_a_quest_that_is_not_finished(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(progress=300, target=900)))
    service = make_service(game_manager, native)

    ok, message, captcha = service.claim_reward("1")

    assert ok is False
    assert captcha is False
    assert message == "That quest is not finished yet"
    assert native.claims == []


def test_claim_is_idempotent_when_discord_already_recorded_it(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(completed=True, claimed=True)))
    service = make_service(game_manager, native)

    ok, message, _captcha = service.claim_reward("1")

    assert ok is True
    assert "already claimed" in message
    assert native.claims == []


def test_finishing_a_play_quest_posts_a_notification(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("1", target=100)))
    notifier = FakeNotifier()
    service = make_service(game_manager, native, notifier=notifier)
    service.start_quest("1")
    native.credited["1"] = 100

    service._monitor_tick(service._beat_next + 0.1)

    assert notifier.finished == [("Test Quest", "700 Orbs")]
    assert service._playing is None


def test_finishing_a_video_quest_posts_a_notification(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("2", kind="watch", target=60, orbs=200)))
    notifier = FakeNotifier()
    service = make_service(game_manager, native, notifier=notifier)
    service.start_queue(["2"])

    def completed_progress(quest_id, timestamp, task_key=None):
        native.progress_posts.append((str(quest_id), timestamp))
        return {"ok": True, "status": 200, "completed": True, "progress": None}

    native.send_video_progress = completed_progress
    service._monitor_tick(service._watch_next + 0.1)

    assert notifier.finished == [("Test Quest", "200 Orbs")]


def test_a_stopped_quest_does_not_notify(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("1", target=900)))
    notifier = FakeNotifier()
    service = make_service(game_manager, native, notifier=notifier)
    service.start_quest("1")

    service.stop_quest("1")

    assert notifier.finished == []


def test_a_quest_completed_outside_a_run_posts_a_notification(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(completed=True, progress=900)))
    notifier = FakeNotifier()
    service = make_service(game_manager, native, notifier=notifier)

    service.list_quests()

    assert notifier.finished == [("Test Quest", "700 Orbs")]


def test_a_completed_quest_is_announced_once(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(completed=True, progress=900)))
    notifier = FakeNotifier()
    service = make_service(game_manager, native, notifier=notifier)

    service.list_quests()
    service.invalidate()
    service.list_quests(force=True)

    assert notifier.finished == [("Test Quest", "700 Orbs")]


def test_a_claimed_completion_is_not_announced(game_manager, cached_game):
    native = FakeNative(payload=payload(quest(completed=True, claimed=True)))
    notifier = FakeNotifier()
    service = make_service(game_manager, native, notifier=notifier)

    service.list_quests()

    assert notifier.finished == []


def test_a_finished_quest_pushes_the_new_state(game_manager, cached_game):
    native = FakeNative(payload=payload(quest("1", target=100)))
    service = make_service(game_manager, native)
    pushes = []
    service.on_change = lambda: pushes.append("changed")
    service.start_quest("1")
    native.credited["1"] = 100

    service._monitor_tick(service._beat_next + 0.1)

    assert pushes == ["changed", "changed"]


def test_list_quests_short_circuits_when_discord_is_unpatched(game_manager):
    native = FakeNative(
        state={
            "installed": True,
            "running": True,
            "connected": False,
            "hint": "Discord is running without the endpoint.",
        }
    )
    service = make_service(game_manager, native)
    listing = service.list_quests(force=True)
    assert listing["connected"] is False
    assert listing["effective_method"] == "dummy"
    assert listing["quests"] == []
    assert listing["prefs"]["quest_method"] == "heartbeat"
    assert native.reads == 0


def test_dummy_mode_adds_detected_quest_game_to_library_and_runs_dummy(
    game_manager, cached_game, monkeypatch
):
    started = []
    stopped = []
    running_ids = set()

    def fake_start(game_id, exe_path, game_name="Game"):
        started.append((game_id, exe_path, game_name))
        running_ids.add(game_id)
        return 4242

    def fake_stop(game_id):
        stopped.append(game_id)
        running_ids.discard(game_id)
        return True

    monkeypatch.setattr(game_manager.process_mgr, "start_process", fake_start)
    monkeypatch.setattr(game_manager.process_mgr, "stop_process", fake_stop)
    monkeypatch.setattr(
        game_manager.process_mgr, "is_running", lambda gid: gid in running_ids
    )

    data = payload(quest("1", app_id="100", target=900, progress=0))
    native = FakeNative(payload=data)
    service = make_service(game_manager, native)
    service.update_prefs({"quest_method": "dummy"})

    ok, message = service.start_quest("1")
    assert ok is True
    assert "dummy" in message.lower()
    assert native.heartbeats == []
    assert game_manager.is_in_library(100) is True
    assert started and started[0][0] == 100
    assert started[0][1].name == "testgame.exe"
    assert started[0][1].is_file()

    # Discord credits progress naturally; monitor detects completion and holds dummy during tail.
    native.payload["quests"][0]["progress"] = 900
    native.payload["quests"][0]["completedAt"] = "2026-01-01T00:15:00+00:00"
    service._monitor_tick(service._beat_next + 0.1)

    assert service._playing is None
    assert stopped == []
    assert service._play_ready_at > time.monotonic()

    # Once the randomized tail ends, the dummy process stops cleanly.
    service._monitor_tick(service._play_ready_at + 0.5)
    assert stopped == [100]
    assert native.heartbeats == []


def test_add_quest_to_library_registers_uncached_quest_game(game_manager):
    native = FakeNative(payload=payload(quest("9", app_id="999", game="New Quest Game")))
    service = make_service(game_manager, native)

    ok, _msg = service.add_quest_to_library("9")

    assert ok is True
    assert game_manager.is_in_library(999) is True
    lib_game = game_manager.db.get_library_game(999)
    assert lib_game is not None
    assert lib_game.process_name == "NewQuestGame.exe"


def test_catalogue_quest_works_when_discord_is_unpatched(
    game_manager, cached_game, monkeypatch
):
    running_ids = set()
    stopped = []

    def fake_start(game_id, exe_path, game_name="Game"):
        running_ids.add(game_id)
        return 5151

    def fake_stop(game_id):
        stopped.append(game_id)
        running_ids.discard(game_id)
        return True

    monkeypatch.setattr(game_manager.process_mgr, "start_process", fake_start)
    monkeypatch.setattr(game_manager.process_mgr, "stop_process", fake_stop)
    monkeypatch.setattr(
        game_manager.process_mgr, "is_running", lambda gid: gid in running_ids
    )

    native = FakeNative(
        state={"installed": True, "running": True, "connected": False, "hint": "unpatched"}
    )
    service = make_service(game_manager, native)

    ok, _msg = service.start_catalogue_quest(100, target_minutes=15)
    assert ok is True
    assert game_manager.is_in_library(100) is True
    assert service._playing == "manual:100"

    listing = service.list_quests()
    assert listing["connected"] is False
    assert listing["effective_method"] == "dummy"
    assert len(listing["quests"]) == 1
    assert listing["quests"][0]["id"] == "manual:100"
    assert listing["quests"][0]["state"] == "running"
    assert listing["quests"][0]["run_via"] == "dummy"

    # Timer reaches 15 min -> enters session tail, then stops dummy process after tail.
    service._monitor_tick(service._playing_at + 901.0)
    assert service._playing is None
    assert stopped == []
    service._monitor_tick(service._play_ready_at + 0.5)
    assert stopped == [100]


def test_heartbeat_mode_blocks_when_account_quest_access_suspended(
    game_manager, cached_game
):
    data = payload(quest("1", app_id="100"))
    data["suspendedUntil"] = "2026-09-10T00:00:00+00:00"
    native = FakeNative(payload=data)
    service = make_service(game_manager, native)
    service.list_quests()

    ok, message = service.start_quest("1")
    assert ok is False
    assert "restricted" in message.lower()
    assert native.heartbeats == []


def test_quest_rng_ranges_and_windows_pids():
    import random

    from launcher.quests.rng import QuestRng

    rng = QuestRng(random.Random(1337))
    for _ in range(50):
        tail = rng.play_tail_seconds(2)
        assert 48.0 <= tail <= 120.0
        assert rng.play_tail_seconds(0) == 0.0
        chance = rng.video_pause_chance()
        assert 0.05 <= chance <= 0.10
        pause = rng.video_pause_duration()
        assert 1.0 <= pause <= 10.999
        step = rng.video_step_delay()
        assert 7.0 <= step <= 9.5
        beat = rng.play_beat_delay(20.0)
        assert 19.15 <= beat <= 21.65
        pid = rng.windows_pid()
        assert 4096 <= pid < 65532 and pid % 4 == 0


def test_completed_play_quest_keeps_presence_alive_during_tail_with_no_extra_heartbeats(
    game_manager, cached_game, tmp_path
):
    native = FakeNative(payload=payload(quest("1", app_id="100", target=100)))
    path = tmp_path / "tail.json"
    path.write_text(
        json.dumps({"run_mode": "activity", "play_session_tail_min": 2}),
        encoding="utf-8",
    )
    service = make_service(game_manager, native, prefs_path=path)
    service.start_quest("1")
    assert native.game_clears == 0
    beats_before = len(native.heartbeats)

    native.credited["1"] = 100
    service._monitor_tick(service._beat_next + 0.1)

    # Quest finished: no more heartbeats, but presence stays active during 40%-100% tail.
    assert service._playing is None
    assert len(native.heartbeats) == beats_before + 1
    assert native.game_clears == 0
    remaining = service._play_ready_at - time.monotonic()
    assert 47.0 <= remaining <= 121.0

    # Advancing past the tail closes the lingering presence cleanly without extra heartbeats.
    service._monitor_tick(service._play_ready_at + 0.5)
    assert native.game_clears == 1
    assert len(native.heartbeats) == beats_before + 1


def test_video_quest_simulates_random_unfocused_pause_without_advancing_time(
    game_manager, cached_game
):
    from launcher.quests.rng import QuestRng

    class AlwaysPauseRng(QuestRng):
        def should_pause_video(self, chance: float) -> bool:
            return True

        def video_pause_duration(self) -> float:
            return 4.321

    native = FakeNative(payload=payload(quest("2", kind="watch", target=180, progress=10)))
    service = QuestService(
        game_manager,
        native=native,
        prefs_path=Path(tempfile.mkdtemp(prefix="dcgl-prefs-")) / "settings.json",
        monitor=False,
        activity=FakeRpc(),
        rng=AlwaysPauseRng(),
    )
    service.start_queue(["2"])

    # First post succeeds normally (_watch_posts == 0 -> no pause on first tick).
    t1 = service._watch_next + 0.1
    service._monitor_tick(t1)
    assert len(native.progress_posts) == 1
    seconds_after_first = service._watch_seconds

    # Second tick triggers simulated pause for 4.321s; no post, watch_seconds frozen.
    t2 = service._watch_next + 0.1
    service._monitor_tick(t2)
    assert len(native.progress_posts) == 1
    assert service._watch_paused_until == pytest.approx(t2 + 4.321, abs=0.01)
    assert service._watch_seconds == seconds_after_first

    # Mid-pause tick does nothing.
    service._monitor_tick(t2 + 2.0)
    assert len(native.progress_posts) == 1
    assert service._watch_seconds == seconds_after_first

    # After pause expires, resumes and resets _watch_last without adding paused seconds.
    service._monitor_tick(t2 + 5.0)
    assert service._watch_paused_until == 0.0
    assert service._watch_seconds == seconds_after_first


class PrivacyFakeNative(FakeNative):
    def __init__(self, *args, activity_sharing: bool | None = True, **kwargs):
        super().__init__(*args, **kwargs)
        self.activity_sharing = activity_sharing
        self.sharing_history: list[bool] = []
        self.show_calls: list[tuple[int, str, str, bool]] = []

    def get_activity_sharing(self) -> bool | None:
        return self.activity_sharing

    def set_activity_sharing(self, enabled: bool) -> dict:
        previous = self.activity_sharing
        self.activity_sharing = bool(enabled)
        self.sharing_history.append(bool(enabled))
        return {"ok": True, "value": self.activity_sharing, "previous": previous}

    def show_game_activity(
        self,
        application_id: int,
        name: str,
        executable_path: str = "",
        pid: int | None = None,
        silent: bool = False,
    ) -> dict:
        self.show_calls.append((int(application_id), name, executable_path, bool(silent)))
        self.games.append((int(application_id), name))
        return {"ok": True, "silent": bool(silent)}


def test_private_dummy_mode_suppresses_activity_through_tail_and_restores(
    game_manager, cached_game, tmp_path, monkeypatch
):
    from launcher.quests.play import _PRIVACY_BREADCRUMB_KEY

    running: set[int] = set()
    events: list[str] = []
    native = PrivacyFakeNative(payload=payload(quest("1", app_id="100", target=100)))

    orig_set = native.set_activity_sharing

    def tracked_set(enabled: bool) -> dict:
        events.append(f"share:{enabled}")
        return orig_set(enabled)

    native.set_activity_sharing = tracked_set

    monkeypatch.setattr(
        game_manager,
        "ensure_game_in_library",
        lambda gid, **kw: (True, "ok"),
    )
    monkeypatch.setattr(
        game_manager.process_mgr,
        "is_running",
        lambda gid: gid in running,
    )
    monkeypatch.setattr(
        game_manager,
        "start_game",
        lambda gid: (events.append(f"start:{gid}"), running.add(gid), (True, "ok"))[2],
    )
    monkeypatch.setattr(
        game_manager,
        "stop_game",
        lambda gid: (events.append(f"stop:{gid}"), running.discard(gid), (True, "ok"))[2],
    )

    path = tmp_path / "dummy_private.json"
    path.write_text(
        json.dumps(
            {
                "quest_method": "dummy",
                "run_mode": "silent",
                "play_session_tail_min": 2,
            }
        ),
        encoding="utf-8",
    )
    service = make_service(game_manager, native, prefs_path=path)

    ok, _ = service.start_quest("1")
    assert ok is True
    # Activity sharing must be paused BEFORE the dummy executable starts.
    assert events == ["share:False", "start:100"]
    assert native.activity_sharing is False
    assert game_manager.db.get_metadata_value(_PRIVACY_BREADCRUMB_KEY) == "1"

    # Quest completes -> enters tail; sharing remains paused while dummy is still running.
    native.payload = payload(quest("1", app_id="100", target=100, progress=100, completed=True))
    service._monitor_tick(service._beat_next + 0.1)
    assert service._playing is None
    assert 100 in running
    assert native.activity_sharing is False

    # Tail expires -> dummy stops BEFORE Share my activity is restored.
    service._monitor_tick(service._play_ready_at + 0.5)
    assert 100 not in running
    assert native.activity_sharing is True
    assert events == ["share:False", "start:100", "stop:100", "share:True"]
    assert game_manager.db.get_metadata_value(_PRIVACY_BREADCRUMB_KEY) == ""


def test_private_heartbeat_mode_registers_silently_and_restores_on_stop(
    game_manager, cached_game, tmp_path
):
    from launcher.quests.play import _PRIVACY_BREADCRUMB_KEY

    native = PrivacyFakeNative(payload=payload(quest("1", app_id="100")))
    path = tmp_path / "hb_private.json"
    path.write_text(
        json.dumps(
            {
                "quest_method": "heartbeat",
                "run_mode": "silent",
                "play_session_tail_min": 0,
            }
        ),
        encoding="utf-8",
    )
    service = make_service(game_manager, native, prefs_path=path)

    ok, message = service.start_quest("1")
    assert ok is True
    assert message == "Crediting Test Quest"
    assert native.activity_sharing is False
    assert native.show_calls == [(100, "Test Game", "testgame.exe", True)]
    assert service._rpc.shows == []
    assert game_manager.db.get_metadata_value(_PRIVACY_BREADCRUMB_KEY) == "1"

    service.stop_quest("1")
    assert native.game_clears == 1
    assert native.activity_sharing is True
    assert game_manager.db.get_metadata_value(_PRIVACY_BREADCRUMB_KEY) == ""


def test_private_mode_preserves_already_disabled_activity_sharing(
    game_manager, cached_game, tmp_path
):
    from launcher.quests.play import _PRIVACY_BREADCRUMB_KEY

    native = PrivacyFakeNative(
        payload=payload(quest("1", app_id="100")),
        activity_sharing=False,
    )
    path = tmp_path / "already_off.json"
    path.write_text(
        json.dumps({"run_mode": "silent", "play_session_tail_min": 0}),
        encoding="utf-8",
    )
    service = make_service(game_manager, native, prefs_path=path)

    service.start_quest("1")
    service.stop_quest("1")

    assert native.sharing_history == []
    assert native.activity_sharing is False
    assert game_manager.db.get_metadata_value(_PRIVACY_BREADCRUMB_KEY) in (None, "")


def test_crash_recovery_breadcrumb_restores_activity_sharing_on_reconnect(
    game_manager, cached_game
):
    from launcher.quests.play import _PRIVACY_BREADCRUMB_KEY

    game_manager.db.set_metadata_value(_PRIVACY_BREADCRUMB_KEY, "1")
    native = PrivacyFakeNative(
        payload=payload(quest("1", app_id="100")),
        activity_sharing=False,
    )
    service = make_service(game_manager, native)

    service.list_quests()

    assert native.activity_sharing is True
    assert native.sharing_history == [True]
    assert game_manager.db.get_metadata_value(_PRIVACY_BREADCRUMB_KEY) == ""


def test_toggling_profile_status_mid_run_updates_privacy_live(
    game_manager, cached_game, tmp_path
):
    native = PrivacyFakeNative(payload=payload(quest("1", app_id="100")))
    path = tmp_path / "live_toggle.json"
    path.write_text(
        json.dumps({"run_mode": "silent", "play_session_tail_min": 0}),
        encoding="utf-8",
    )
    service = make_service(game_manager, native, prefs_path=path)

    service.start_quest("1")
    assert native.activity_sharing is False
    assert native.show_calls[-1][3] is True

    service.update_prefs({"run_mode": "activity"})
    assert native.activity_sharing is True
    assert native.show_calls[-1][3] is False

    service.update_prefs({"run_mode": "silent"})
    assert native.activity_sharing is False
    assert native.show_calls[-1][3] is True

    service.shutdown()
    assert native.activity_sharing is True


def test_back_to_back_private_queued_quests_do_not_flicker_activity_sharing(
    game_manager, cached_game, tmp_path
):
    native = PrivacyFakeNative(
        payload=payload(quest("1", app_id="100", target=100), quest("2", app_id="200", target=100))
    )
    path = tmp_path / "queue_private.json"
    path.write_text(
        json.dumps({"run_mode": "silent", "play_session_tail_min": 0}),
        encoding="utf-8",
    )
    service = make_service(game_manager, native, prefs_path=path)

    service.start_queue(["1", "2"])
    assert service._playing == "1"
    assert native.sharing_history == [False]

    # Quest 1 finishes and Quest 2 starts immediately with zero flicker.
    native.credited["1"] = 100
    service._monitor_tick(service._beat_next + 0.1)
    assert service._playing == "2"
    assert native.sharing_history == [False]

    # Quest 2 finishes -> now Share my activity is restored once.
    native.credited["2"] = 100
    service._monitor_tick(service._beat_next + 0.1)
    assert service._playing is None
    assert native.sharing_history == [False, True]
