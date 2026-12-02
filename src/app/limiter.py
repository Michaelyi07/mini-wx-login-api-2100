"""Redis fixed-window per-IP login rate limiter.

Key: mini:login:{ip}. INCR + EXPIRE run as one Lua script so the window key
can never be left without a TTL (an INCR without EXPIRE would rate-limit that
IP forever). Requests 1..limit pass; request limit+1 is rejected until the
window expires.
"""
import redis

_ATOMIC_WINDOW = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return count
"""


class RateLimiter:
    def __init__(self, client: redis.Redis, limit: int, window_seconds: int) -> None:
        self._client = client
        self._limit = limit
        self._window = window_seconds
        self._script = client.register_script(_ATOMIC_WINDOW)

    def check(self, ip: str) -> bool:
        """Returns True if allowed (increments the counter), False if over limit."""
        key = f"mini:login:{ip}"
        count = int(self._script(keys=[key], args=[self._window]))
        return count <= self._limit
