import json

from launcher import prefs


def test_defaults_when_no_file(tmp_path):
    assert prefs.load(tmp_path / "missing.json") == {
        "play_session_tail_min": 2,
        "run_mode": "activity",
        "quest_method": "heartbeat",
        "test_mode": False,
    }


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    prefs.save({"play_session_tail_min": 7}, path)
    assert prefs.load(path) == {
        "play_session_tail_min": 7,
        "run_mode": "activity",
        "quest_method": "heartbeat",
        "test_mode": False,
    }
    assert json.loads(path.read_text(encoding="utf-8"))["play_session_tail_min"] == 7


def test_save_merges_into_existing_values(tmp_path):
    path = tmp_path / "settings.json"
    prefs.save({"play_session_tail_min": 7}, path)
    saved = prefs.save({"play_session_tail_min": 5}, path)
    assert saved == {
        "play_session_tail_min": 5,
        "run_mode": "activity",
        "quest_method": "heartbeat",
        "test_mode": False,
    }


def test_unknown_keys_are_dropped(tmp_path):
    assert prefs.save({"nonsense": 1, "hide_activity": True}, tmp_path / "s.json") == {
        "play_session_tail_min": 2,
        "run_mode": "activity",
        "quest_method": "heartbeat",
        "test_mode": False,
    }


def test_tail_is_clamped_and_coerced(tmp_path):
    assert prefs.save({"play_session_tail_min": 500}, tmp_path / "s.json")[
        "play_session_tail_min"
    ] == prefs.MAX_TAIL_MINUTES
    assert prefs.save({"play_session_tail_min": -4}, tmp_path / "s2.json")[
        "play_session_tail_min"
    ] == 0
    assert prefs.save({"play_session_tail_min": "6"}, tmp_path / "s3.json")[
        "play_session_tail_min"
    ] == 6


def test_corrupt_file_falls_back_to_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json", encoding="utf-8")
    assert prefs.load(path)["play_session_tail_min"] == 2


def test_update_only_touches_named_values(tmp_path):
    path = tmp_path / "settings.json"
    prefs.update(path, play_session_tail_min=9)
    assert prefs.update(path, play_session_tail_min=3) == {
        "play_session_tail_min": 3,
        "run_mode": "activity",
        "quest_method": "heartbeat",
        "test_mode": False,
    }


def test_run_mode_keeps_known_values_and_drops_others(tmp_path):
    assert prefs.save({"run_mode": "silent"}, tmp_path / "a.json")["run_mode"] == "silent"
    assert prefs.save({"run_mode": "loud"}, tmp_path / "b.json")["run_mode"] == "activity"
    assert prefs.save({"run_mode": None}, tmp_path / "c.json")["run_mode"] == "activity"


def test_quest_method_keeps_known_values_and_drops_others(tmp_path):
    assert prefs.save({"quest_method": "dummy"}, tmp_path / "a.json")["quest_method"] == "dummy"
    assert prefs.save({"quest_method": "DUMMY"}, tmp_path / "b.json")["quest_method"] == "dummy"
    assert prefs.save({"quest_method": "magic"}, tmp_path / "c.json")["quest_method"] == "heartbeat"
    assert prefs.save({"quest_method": 123}, tmp_path / "d.json")["quest_method"] == "heartbeat"


def test_test_mode_only_accepts_booleans(tmp_path):
    assert prefs.save({"test_mode": True}, tmp_path / "a.json")["test_mode"] is True
    assert prefs.save({"test_mode": "on"}, tmp_path / "b.json")["test_mode"] is False
    assert prefs.save({"test_mode": 1}, tmp_path / "c.json")["test_mode"] is False


def test_default_path_honours_data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("DCGL_DATA_DIR", str(tmp_path))
    assert prefs.default_path() == tmp_path / "settings.json"
