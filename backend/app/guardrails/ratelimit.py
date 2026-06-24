"""Public-demo anti-spam: per-session limits + a global ceiling + a daily cost cap.

Keyed by SESSION (per browser), NOT by IP, so users behind the same network/NAT are never throttled
together. Numbers are generous - they only stop automated floods. Real money is bounded by the
daily cost cap, which only LLM-backed turns count against.
  allow_turn(session) - every chat turn (intake/menu turns are free, so this is generous)
  allow_llm(session)  - only LLM-backed turns (free chat / info): per-session burst + daily cost cap
"""
import threading
import time
from collections import defaultdict, deque

from app.config import settings


class RateLimiter:
    def __init__(self, max_hits: int, window_s: int):
        self.max = max_hits
        self.window = window_s
        self._hits = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.time()
        with self._lock:
            dq = self._hits[key]
            while dq and dq[0] < now - self.window:
                dq.popleft()
            if len(dq) >= self.max:
                return False
            dq.append(now)
            return True


class DailyCostCap:
    def __init__(self, cap_usd: float):
        self.cap = cap_usd
        self._spent = 0.0
        self._day = time.gmtime().tm_yday
        self._lock = threading.Lock()

    def _roll(self):
        day = time.gmtime().tm_yday
        if day != self._day:
            self._day, self._spent = day, 0.0

    def allow(self) -> bool:
        with self._lock:
            self._roll()
            return self._spent < self.cap

    def add(self, usd: float):
        with self._lock:
            self._roll()
            self._spent += max(0.0, float(usd or 0))


_global = RateLimiter(settings.global_limit_max, settings.global_limit_window)
_session_turn = RateLimiter(settings.session_limit_max, settings.session_limit_window)
_session_llm = RateLimiter(settings.rate_burst_max, settings.rate_burst_window)
cost_cap = DailyCostCap(settings.daily_max_spend_usd)


def allow_turn(session: str) -> tuple[bool, str]:
    if not _global.allow("ALL"):
        return False, "The demo is very busy right now. Please try again in a moment."
    if not _session_turn.allow(session):
        return False, "That was quick - give it a second and try again."
    return True, ""


def allow_llm(session: str) -> tuple[bool, str]:
    if not _session_llm.allow(session):
        return False, "You're sending questions very quickly - please pause for a moment."
    if not cost_cap.allow():
        return False, "The demo has hit its usage cap for today. Please try again tomorrow."
    return True, ""
