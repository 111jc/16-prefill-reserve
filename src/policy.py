"""Scheduler interface. There is no target output length or reference stream in View."""
from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
from math import ceil

from workload import class_id


def pages(tokens, block):
    return (tokens + block - 1) // block


def charge(cached, added, block):
    return pages(cached + added, block) - pages(cached, block)


@dataclass(frozen=True, slots=True)
class View:
    rid: int
    prompt: int
    generated: int
    cached: int
    last: float


class Forecast:
    def __init__(self, samples, percentile):
        self.bins = [sorted(o for p, o in samples if class_id(p) == k) for k in (0, 1)]
        self.all = sorted(o for _, o in samples)
        self.percentile = percentile
        self.remaining = lru_cache(maxsize=1024)(self._remaining)

    def _remaining(self, k, g, p):
        seq = self.bins[k]
        start = bisect_right(seq, g)
        if start == len(seq):
            seq = self.all
            start = bisect_right(seq, g)
        if start == len(seq):
            return max(1, 512 - p - g + 1)
        return seq[start + ceil((len(seq) - start) * self.percentile) - 1] - g


POLICIES = ("native", "fixed", "sarathi", "deadline", "free", "class", "slots", "reserve")
CANDIDATES = (64, 32, 16, 8, 4, 2, 1)
GRID = {"native": [64], "fixed": [8, 24, 64], "sarathi": [8, 24, 64],
        "deadline": [0.8, 1., 1.2], "slots": [2, 4, 8],
        "free": [0.125, 0.25, 0.5], "class": [0.125, 0.25, 0.5], "reserve": [0.125, 0.25, 0.5]}


def fits(free, decode, added, reserve):
    return decode + added + reserve <= free


def choose(kind, param, *, free, capacity, block, active, pending, left, now, slo,
           cost, forecast, margin, residents):
    d = sum(charge(v.cached, 1, block) for v in active)
    assert d <= free
    n = len(active)
    space = free - d
    hold = 0
    forecasts = []
    if kind in ("reserve", "class"):
        for v in active:
            if kind == "class":
                q = max(1, forecast.remaining(class_id(v.prompt), 0, v.prompt) - v.generated)
            else:
                q = forecast.remaining(class_id(v.prompt), v.generated, v.prompt)
            forecasts.append(q)
            hold += charge(v.cached + 1, q - 1, block)
        hold = min(hold, int(capacity * param), space)
    elif kind == "free" and active:
        hold = min(space, int(capacity * param))
    if pending is None or (kind == "slots" and pending.cached == 0 and residents >= param):
        return 0, d, hold, forecasts
    budget = 64 - n
    if kind in ("native", "sarathi"):
        budget = min(budget, max(0, int(param) - n))
    if kind == "fixed":
        budget = min(budget, int(param))
    ceiling = min(left, budget)
    if kind in ("native", "fixed", "sarathi"):
        # Any token prefix up to the fixed budget, including existing page slack.
        physical = (pages(pending.cached, block) + space) * block - pending.cached
        return min(ceiling, physical), d, hold, forecasts
    deadline = min((v.last + slo - now for v in active), default=float("inf"))
    factor = param if kind == "deadline" else margin
    for c in dict.fromkeys(min(x, ceiling) for x in CANDIDATES):
        if c > 0 and fits(free, d, charge(pending.cached, c, block), hold):
            if not n or cost(n, c) * factor <= deadline:
                return c, d, hold, forecasts
    return 0, d, hold, forecasts

