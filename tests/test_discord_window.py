from __future__ import annotations

from launcher import discord_window


class FakeNative:
    def __init__(self, results):
        self.results = list(results)
        self.opened = 0
        self.clicks = 0

    def open_quest_page(self):
        self.opened += 1
        return True

    def click_claim_reward(self, quest_id, name, game_name):
        self.clicks += 1
        if self.results:
            return self.results.pop(0)
        return {"ok": False, "reason": "no-button"}


class FakeService:
    def __init__(self, native):
        self.native = native
        self.notifier = None
        self.invalidated = 0

    def quest_labels(self, quest_id):
        return ("Test Quest", "Test Game")

    def invalidate(self):
        self.invalidated += 1


def test_the_current_page_is_clicked_before_the_quest_route(monkeypatch):
    monkeypatch.setattr(discord_window, "_focus_discord", lambda: True)
    monkeypatch.setattr(discord_window.time, "sleep", lambda _seconds: None)
    native = FakeNative([{"ok": True}])
    service = FakeService(native)
    events = []

    pressed = discord_window.claim_in_client(service, "1", "message", events.append)

    assert pressed is True
    assert native.opened == 0
    assert native.clicks == 1
    assert service.invalidated == 1
    assert events == [{"type": "quests_changed"}]


def test_the_quest_route_is_only_used_when_nothing_is_on_screen(monkeypatch):
    monkeypatch.setattr(discord_window, "_focus_discord", lambda: True)
    monkeypatch.setattr(discord_window.time, "sleep", lambda _seconds: None)
    native = FakeNative([{"ok": False, "reason": "no-button"}] * 4 + [{"ok": True}])
    service = FakeService(native)

    pressed = discord_window.claim_in_client(service, "1", "message", lambda _event: None)

    assert pressed is True
    assert native.opened == 1
    assert native.clicks == 5


def test_an_ambiguous_claim_card_is_not_retried_on_another_route(monkeypatch):
    monkeypatch.setattr(discord_window, "_focus_discord", lambda: True)
    monkeypatch.setattr(discord_window.time, "sleep", lambda _seconds: None)
    native = FakeNative([{"ok": False, "reason": "ambiguous"}])
    service = FakeService(native)

    pressed = discord_window.claim_in_client(service, "1", "message", lambda _event: None)

    assert pressed is False
    assert native.opened == 0
    assert native.clicks == 1
