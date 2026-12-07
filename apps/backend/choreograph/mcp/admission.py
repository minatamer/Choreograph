"""Bound tool traffic per verified OAuth grant without changing workspace state."""

from collections import OrderedDict
from collections.abc import Callable
from threading import Lock
from time import monotonic


class GrantAdmission:
    def __init__(self, *, capacity: int = 60, max_grants: int = 2048, clock: Callable[[], float] = monotonic):
        self.capacity = capacity
        self.max_grants = max_grants
        self.clock = clock
        self.lock = Lock()
        self.buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()

    def take(self, grant_id: str, cost: int) -> bool:
        with self.lock:
            now = self.clock()
            current = self.buckets.pop(grant_id, None)
            if current is None and len(self.buckets) >= self.max_grants:
                # Retired counters may be reclaimed once they would fully replenish.
                oldest = next(iter(self.buckets.values()))
                if now - oldest[1] < self.capacity:
                    return False
                self.buckets.popitem(last=False)
            balance, previous = current if current is not None else (self.capacity, now)
            # One additional unit per second, up to the normal discovery/tool burst.
            balance = min(self.capacity, balance + max(0, now - previous))
            allowed = balance >= cost
            self.buckets[grant_id] = (balance - cost if allowed else balance, now)
            return allowed
