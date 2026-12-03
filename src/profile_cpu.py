import json
import os
import time
from pathlib import Path
for v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[v] = "1"
import numpy as np

from model import Model, Pool
from workload import qrank


def main():
    path = Path("results")
    path.mkdir(exist_ok=True)
    model = Model()
    ns, cs = [0, 1, 2, 4, 8, 16], [0, 1, 2, 4, 8, 16, 32, 64]
    profile = {"n": ns, "c": cs, "p50": {}, "p90": {}, "samples_ms": {}}
    started = time.perf_counter()
    for n in ns:
        for c in cs:
            pool = Pool(480, 8, model)
            for mem in (pool.k, pool.v):
                mem.fill(0.)
            samples = []
            if n + c:
                for index, context in enumerate([24] + [16, 40, 72] * 4):
                    lengths = [1] * n + ([c] if c else [])
                    groups = []
                    for rid, k in enumerate(lengths):
                        pool.grow(rid, 72 + k)
                        groups.append((pool.slots(rid, context + k), (277,) * k))
                    before = time.perf_counter_ns()
                    model.forward(pool, groups)
                    if index:
                        samples.append((time.perf_counter_ns() - before) / 1e6)
            else:
                samples = [0.]
            key = f"{n},{c}"
            profile["samples_ms"][key] = samples
            for dest, quant in [("p50", .5), ("p90", .9)]:
                t = qrank(samples, quant)
                if n:
                    t = max(t, profile[dest][f"{ns[ns.index(n)-1]},{c}"])
                if c:
                    t = max(t, profile[dest][f"{n},{cs[cs.index(c)-1]}"])
                profile[dest][key] = t
    profile["wall_seconds"] = time.perf_counter() - started
    (path / "profile.json").write_text(json.dumps(profile, indent=2))
    print("profile (ms) n=1,4,8 @ c=0,8,64",
          [[round(profile["p90"][f"{n},{c}"], 3) for c in (0, 8, 64)] for n in (1, 4, 8)])
    print("median no decode at c=32", profile["p50"]["0,32"], "wall", profile["wall_seconds"])


if __name__ == "__main__":
    main()

