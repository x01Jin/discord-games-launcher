from __future__ import annotations

import math
import secrets
from typing import Any

_DEFAULT_SOURCE = secrets.SystemRandom()

VIDEO_PAUSE_CHANCE_MIN = 0.05
VIDEO_PAUSE_CHANCE_MAX = 0.10
VIDEO_PAUSE_MIN_SECONDS = 1.0
VIDEO_PAUSE_MAX_SECONDS = 10.999
PLAY_TAIL_MIN_RATIO = 0.40
PLAY_TAIL_MAX_RATIO = 1.00


class QuestRng:
    """Cryptographically backed RNG for natural quest timing and jitter.

    Uses secrets.SystemRandom (BCryptGenRandom on Windows) by default so
    intervals, session tails, video pauses, and PIDs have no predictable
    Mersenne Twister state and carry full millisecond entropy.
    """

    def __init__(self, source: Any | None = None) -> None:
        self._rng = source if source is not None else _DEFAULT_SOURCE

    def uniform_ms(self, low: float, high: float) -> float:
        if high <= low:
            return round(float(low), 3)
        value = low + self._rng.random() * (high - low)
        return round(value, 3)

    def skewed_ms(
        self, low: float, high: float, mean: float | None = None
    ) -> float:
        """Truncated exponential sample in [low, high] with ms precision.

        Produces human-like right-skewed durations (mostly shorter pauses with
        occasional longer ones) while staying strictly bounded.
        """
        if high <= low:
            return round(float(low), 3)
        span = high - low
        scale = (
            max(0.05, mean - low)
            if mean is not None and low < mean < high
            else span * 0.38
        )
        for _ in range(24):
            u = self._rng.random()
            if u <= 0.0:
                continue
            candidate = low + (-scale * math.log(u))
            if low <= candidate <= high:
                return round(candidate, 3)
        return self.uniform_ms(low, high)

    def play_beat_delay(self, base: float = 20.0) -> float:
        return self.uniform_ms(max(5.0, base - 0.85), base + 1.65)

    def dummy_refresh_delay(self, base: float = 15.0) -> float:
        return self.uniform_ms(max(5.0, base - 1.5), base + 2.5)

    def play_tail_seconds(self, tail_minutes: int | float) -> float:
        minutes = float(tail_minutes or 0)
        if minutes <= 0:
            return 0.0
        total = minutes * 60.0
        low = total * PLAY_TAIL_MIN_RATIO
        high = total * PLAY_TAIL_MAX_RATIO
        return self.uniform_ms(low, high)

    def video_step_delay(self) -> float:
        return self.uniform_ms(7.0, 9.5)

    def video_pause_chance(self) -> float:
        return round(
            VIDEO_PAUSE_CHANCE_MIN
            + self._rng.random() * (VIDEO_PAUSE_CHANCE_MAX - VIDEO_PAUSE_CHANCE_MIN),
            4,
        )

    def should_pause_video(self, chance: float) -> bool:
        if chance <= 0.0:
            return False
        if chance >= 1.0:
            return True
        return bool(self._rng.random() < chance)

    def video_pause_duration(self) -> float:
        return self.skewed_ms(
            VIDEO_PAUSE_MIN_SECONDS,
            VIDEO_PAUSE_MAX_SECONDS,
            mean=3.8,
        )

    def windows_pid(self) -> int:
        # Windows NT PIDs are multiples of 4.
        if hasattr(self._rng, "randrange"):
            return int(self._rng.randrange(4096, 65532, 4))
        steps = (65532 - 4096) // 4
        return 4096 + int(self._rng.random() * steps) * 4


__all__ = [
    "PLAY_TAIL_MAX_RATIO",
    "PLAY_TAIL_MIN_RATIO",
    "VIDEO_PAUSE_CHANCE_MAX",
    "VIDEO_PAUSE_CHANCE_MIN",
    "VIDEO_PAUSE_MAX_SECONDS",
    "VIDEO_PAUSE_MIN_SECONDS",
    "QuestRng",
]
