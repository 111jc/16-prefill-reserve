"""All request lengths in an experiment are external stop signals to the driver."""
import csv
import hashlib
import math
import random
from dataclasses import dataclass
from datetime import datetime
from functools import cache
from pathlib import Path


@dataclass(frozen=True)
class Job:
    rid: int
    at: float
    prompt: tuple
    limit: int
    row: int = -1


def qrank(values, q):
    if not values:
        return 0.
    return sorted(values)[max(0, math.ceil(len(values) * q) - 1)]


def digest(ids):
    import struct
    return hashlib.sha256(struct.pack(f"<{len(ids)}H", *ids)).hexdigest()


@cache
def azure():
    with open(Path("data/azure-source.csv"), newline="") as f:
        rows = list(csv.DictReader(f))
    assert all(a["TIMESTAMP"] <= b["TIMESTAMP"] for a, b in zip(rows, rows[1:]))
    return rows


def class_id(prompt_len):
    return int(prompt_len > 24)


def make(stream, seed, n, rate, split):
    rng = random.Random(seed)
    content = random.Random(seed + 103901)
    rowids = [-1] * n
    if stream == "azure":
        # Distinct chronological bands and fixed disjoint 96-row windows within each band.
        base = {"history": 0, "cal": 2200, "dev": 4800, "test": 9500}[split]
        start = base + 96 * (seed % 20)
        raw = azure()[start:start + n]
        assert n <= 96 and len(raw) == n
        rowids = list(range(start, start + n))
        ls = [(min(80, max(4, math.ceil(int(r["ContextTokens"]) / 32))),
               min(40, max(2, math.ceil(int(r["GeneratedTokens"]) / 8)))) for r in raw]
        times = [datetime.fromisoformat(r["TIMESTAMP"]) for r in raw]
        arrivals = [(t - times[0]).total_seconds() for t in times]
        horizon = arrivals[-1] * n / (n - 1) if n > 1 and arrivals[-1] else 1.
    else:
        assert n % 8 == 0
        heavy, burst = stream.split("-")
        ls = []
        for _ in range(n // 8):
            if heavy == "heavy":
                pairs = [(8, 4)] * 5 + [(8, 36), (72, 4), (72, 36)]
            else:
                pairs = [(16, 8)] * 3 + [(16, 16), (32, 8)] + [(32, 16)] * 3
            rng.shuffle(pairs)
            ls.extend(pairs)
        # New RNG gives both tail profiles exactly the same arrivals for a paired seed.
        clock = random.Random(seed + 232)
        gaps = [clock.expovariate(1) * (0.12 if i % 8 < 6 else 3.64) if burst == "burst"
                else clock.expovariate(1) for i in range(n)]
        arrivals, t = [], 0.
        for dt in gaps:
            arrivals.append(t)
            t += dt
        horizon = t
    jobs = []
    for i, ((p, out), offset) in enumerate(zip(ls, arrivals)):
        prompt = (1,) + tuple(content.randrange(259, 512) for _ in range(p - 1))
        jobs.append(Job(i, 1000 * offset * n / (rate * horizon), prompt, out, rowids[i]))
    return jobs

