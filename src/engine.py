"""One serialized block allocator and batching loop; two explicit clock backends."""
import math
import time
from dataclasses import dataclass, field

from model import Pool
from policy import View, charge, choose, pages


@dataclass
class State:
    rid: int
    prompt: int
    cached: int = 0
    output: list = field(default_factory=list)
    times: list = field(default_factory=list)
    start: float = -1.
    preempts: int = 0
    replay: int = 0
    lost_until: int = 0
    status: str = "waiting"
    end: float = 0.

    def goal(self):
        return self.prompt + max(0, len(self.output) - 1)

    def decoding(self):
        return bool(self.output) and self.cached == self.goal()

    def view(self):
        return View(self.rid, self.prompt, len(self.output), self.cached, self.times[-1] if self.times else 0.)


class Cost:
    def __init__(self, profile, key):
        self.grid = {}
        nlist, clist = profile["n"], profile["c"]
        for i in range(17):
            for c in range(65):
                ni = next(x for x in nlist if x >= i)
                ci = next(x for x in clist if x >= c)
                self.grid[i, c] = profile[key][f"{ni},{ci}"]

    def __call__(self, n, c):
        return self.grid[n, c]


def run(jobs, mode, kind, param, cfg, predictor, elapsed, forecast, model=None):
    C, b = cfg["capacity"], cfg["block"]
    pool = Pool(C, b, model)
    states = [State(j.rid, len(j.prompt)) for j in jobs]
    live, steps = [], []
    nxt, now = 0, 0.
    epoch = time.perf_counter_ns()
    wall = lambda: (time.perf_counter_ns() - epoch) / 1e6
    while nxt < len(jobs) or live:
        if mode == "cpu":
            now = wall()
        if not live and nxt < len(jobs) and now < jobs[nxt].at:
            if mode == "cpu":
                time.sleep(max(0., (jobs[nxt].at - now) / 1000))
                now = wall()
            else:
                now = jobs[nxt].at
        while nxt < len(jobs) and jobs[nxt].at <= now:
            s = states[nxt]
            if s.prompt > C * b or len(live) >= cfg["queue"]:
                s.status, s.end = "rejected", now
            else:
                live.append(s)
            nxt += 1
        for s in live.copy():
            if now - jobs[s.rid].at >= cfg["timeout_ms"]:
                s.status, s.end = "timeout", now
                pool.release(s.rid)
                live.remove(s)
        for s in live.copy():
            if s.decoding() and s.cached + 1 > C * b:
                s.status, s.end = "capacity", now
                pool.release(s.rid)
                live.remove(s)
        if not live:
            continue
        tic = time.perf_counter_ns()

        def evict(s):
            s.lost_until = max(s.lost_until, s.cached)
            s.preempts += 1
            pool.release(s.rid)
            s.cached = 0

        # Any candidate blocked by the hard physical limit uses the same recovery path.
        while True:
            active = [s for s in live if s.decoding()]
            d = sum(charge(s.cached, 1, b) for s in active)
            free = len(pool.available)
            if d <= free:
                break
            victim = next(s for s in reversed(live) if s.cached)
            evict(victim)
        residents = sum(s.cached > 0 for s in live)
        todo = [s for s in live if not s.decoding() and (s.cached or residents < cfg["slots"])]
        p = todo[0] if todo else None
        views = [s.view() for s in active]
        view_p = p.view() if p else None
        c, d, hold, forecasts = choose(kind, param, free=free, capacity=C, block=b, active=views,
                pending=view_p, left=p.goal() - p.cached if p else 0, now=now,
                slo=cfg["itl_ms"], cost=predictor, forecast=forecast, margin=cfg["margin"],
                residents=residents)
        if not c and not active:
            # Under FIFO prefill a partial request can compete with a replay; keep oldest.
            others = [s for s in live if s is not p and s.cached]
            if others:
                evict(others[-1])
                continue
            if p is not None and p.goal() > C * b:
                p.status, p.end = "capacity", now
                pool.release(p.rid)
                live.remove(p)
                continue
            raise AssertionError(("no progress", kind, views, view_p, residents, free))
        a = charge(p.cached, c, b) if c else 0
        assert d + a + hold <= free
        work = [(s, 1) for s in active] + ([(p, c)] if c else [])
        inputs = []
        for s, count in work:
            before = s.cached
            if s.start < 0:
                s.start = now
            s.replay += max(0, min(before + count, s.lost_until) - before)
            s.cached += count
            pool.grow(s.rid, s.cached)
            if mode == "cpu":
                seq = jobs[s.rid].prompt + tuple(s.output)
                inputs.append((pool.slots(s.rid, s.cached), seq[before:s.cached]))
        assert free - len(pool.available) == d + a
        decision_us = (time.perf_counter_ns() - tic) / 1000
        if mode == "cpu":
            tokens = model.forward(pool, inputs)
            finish = wall()
        else:
            tokens = [0] * len(work)
            finish = now + elapsed(len(active), c)
        # Compact per-step arrays. Raw CPU includes decision, input gather, kernels and
        # logging between timestamps. Wall timestamps always start at offered arrival.
        steps.append([round(now, 6), round(finish, 6), free, d, a, hold, c,
                      p.rid if p else -1, residents, round(decision_us, 3),
                      [[v.rid, v.generated, v.cached, forecasts[k] if forecasts else -1]
                       for k, v in enumerate(views)]])
        for (s, _), token in zip(work, tokens):
            if finish - jobs[s.rid].at >= cfg["timeout_ms"]:
                s.status, s.end = "timeout", finish
                pool.release(s.rid)
                live.remove(s)
                continue
            # Completed reconstruction has no externally visible emission.
            if s.cached == s.prompt + len(s.output):
                s.output.append(int(token))
                s.times.append(finish)
                if len(s.output) == jobs[s.rid].limit:   # driver-only stop signal
                    s.status, s.end = "done", finish
                    pool.release(s.rid)
                    live.remove(s)
        now = finish
    horizon = max(len(jobs) * 1000 / cfg["rate"], max(s.end for s in states))
    return {"horizon_ms": horizon, "run_wall_ms": wall(), "steps": steps,
            "requests": [[j.rid, j.at, len(j.prompt), j.limit, j.row, s.start, s.end,
                          s.status, s.preempts, s.replay, s.output if mode == "cpu" else [],
                          s.times] for j, s in zip(jobs, states)]}


def reference(model, jobs, block):
    """No arrivals, co-batching, chunk selection, timeout, eviction or preemption."""
    result = []
    for j in jobs:
        pool = Pool(pages(len(j.prompt) + j.limit, block), block, model)
        output = []
        for k in range(j.limit):
            length = len(j.prompt) + k
            pool.grow(0, length)
            ids = j.prompt if k == 0 else (output[-1],)
            token, = model.forward(pool, [(pool.slots(0, length), ids)])
            output.append(token)
        result.append(output)
    return result

