import argparse
import csv
import gzip
import hashlib
import json
import os
import random
import statistics
import time
from collections import defaultdict
from pathlib import Path

for env in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[env] = "1"

from engine import Cost, reference, run
from model import Model
from policy import Forecast, GRID, POLICIES, charge
from workload import class_id, make, qrank

STREAMS = ["light-smooth", "light-burst", "heavy-smooth", "heavy-burst", "azure"]
DEFAULT = dict(block=8, queue=128, slots=16, timeout_ms=900., ttft_ms=85., itl_ms=6., margin=1.)
PATH = Path("results")


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def signature(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def table(path, rows):
    rows = list(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)


def samples(split, seeds):
    return [(len(j.prompt), j.limit) for stream in ("light-smooth", "heavy-smooth", "azure")
            for seed in seeds for j in make(stream, seed, 64, 1, split)]


def calibrate():
    before = time.perf_counter()
    history = samples("history", range(1, 9))
    holdout = samples("cal", range(11, 16))
    rows = []
    for tau in [.50, .60, .70, .80, .85, .90, .95, .975, .99, 1.0]:
        f = Forecast(history, tau)
        # A request contributes at fixed landmarks only while alive. These units
        # calibrate an empirical marginal coverage, without an independence claim.
        flags = [f.remaining(class_id(p), g, p) >= o - g
                 for p, o in holdout for g in (1, 4, 8, 16, 32) if o > g]
        rows.append({"tau": tau, "landmarks": len(flags), "coverage": sum(flags) / len(flags)})
    chosen = next((r["tau"] for r in rows if r["coverage"] >= .90), 1.)
    dump(PATH / "calibration.json", {"chosen": chosen, "history": len(history), "cal": len(holdout),
                                     "rows": rows, "seconds": time.perf_counter() - before})
    return Forecast(history, chosen)


def metrics(r):
    cfg = r["cfg"]
    req, steps = r["requests"], r["steps"]
    done = [x for x in req if x[7] == "done"]
    gaps = lambda x: [b - a for a, b in zip(x[11], x[11][1:])]
    def ok(x):
        return x[7] == "done" and x[11][0] - x[1] <= cfg["ttft_ms"] and qrank(gaps(x), .95) <= cfg["itl_ms"]
    n, valid = len(req), sum(ok(x) for x in req)
    short = [x for x in req if x[2] <= 24]
    real_s, at_risk, covered, predictions, hits = 0, 0, 0, 0, 0
    for _, _, _, _, _, held, _, pid, _, _, active in steps:
        if not active or pid < 0:
            continue
        # Diagnose true residual ONLY off the serving path, conditional on observed
        # decoders and a pending prefill. Needed = future growth with no releases.
        need = 0
        for rid, g, cached, q in active:
            rem = req[rid][3] - g
            need += charge(cached + 1, rem - 1, cfg["block"])
            if q >= 0:
                predictions += 1
                hits += rem <= q
        if need > 0:
            at_risk += 1
            covered += held >= need
        real_s += 1
    duration = r["horizon_ms"] / 1000
    total_busy = sum(s[1] - s[0] for s in steps)
    return dict(n=n, done=len(done), valid=valid, good=valid / duration, throughput=len(done) / duration,
                out_tok_s=sum(len(x[11]) for x in req) / duration, attain=valid/n,
                short_ok=sum(ok(x) for x in short)/len(short) if short else None,
                ttft95=qrank([x[11][0] - x[1] for x in done], .95),
                itl95=qrank([qrank(gaps(x), .95) for x in done], .95),
                queue95=qrank([x[5] - x[1] for x in req if x[5] >= 0], .95),
                preempts=sum(x[8] for x in req), preempted=sum(x[8] > 0 for x in req),
                replay=sum(x[9] for x in req), timeout=sum(x[7] == "timeout" for x in req),
                reject=sum(x[7] == "rejected" for x in req), capacity_fail=sum(x[7] == "capacity" for x in req),
                active_busy=sum((s[1] - s[0]) * len(s[10]) for s in steps)/max(1e-12, total_busy),
                peak_res=max((s[8] for s in steps), default=0), reserve_obs=real_s,
                risk_steps=at_risk, cover_steps=covered, predictions=predictions,
                hits=hits, peak_pages=cfg["capacity"] - min((s[2]-s[3]-s[4] for s in steps), default=cfg["capacity"]),
                avg_hold=sum(s[5] for s in steps)/max(1,len(steps)),
                decision_us=qrank([s[9] for s in steps], .5), elapsed_s=duration)


def evaluate(mode, kind, param, settings, stream, seed, n, split, rate, capacity, costs, forecast, model):
    cfg = {**settings, "rate": rate, "capacity": capacity}
    jobs = make(stream, seed, n, rate, split)
    r = run(jobs, mode, kind, param, cfg, *costs, forecast, model)
    r.update(cfg=cfg, mode=mode, policy=kind, param=param, stream=stream, seed=seed)
    return r


def prerequisites():
    profile = read(PATH / "profile.json")
    return Cost(profile, "p90"), Cost(profile, "p50")


def pilot():
    costs, f = prerequisites(), calibrate()
    model = Model()
    rows = []
    for mode in ("sim", "cpu"):
        for rate in (30, 65, 100, 140):
            for pol, par in (("deadline", 1.), ("reserve", .25), ("fixed", 24)):
                r = evaluate(mode, pol, par, DEFAULT, "heavy-burst", 201, 24, "dev",
                             rate, 16, costs, f, model if mode == "cpu" else None)
                rows.append({"mode": mode, "rate": rate, "policy": pol, **metrics(r)})
    table(PATH / "pilot.csv", rows)
    print([(r["mode"],r["rate"],r["policy"],round(r["good"],1),round(r["attain"],2),
            r["preempts"],round(r["ttft95"],1),round(r["itl95"],1)) for r in rows])


def tune(protocol):
    """Three candidate settings per adjustable family, same seeds and workload windows."""
    started = time.perf_counter()
    costs, f = prerequisites(), calibrate()
    rows, best = [], {}
    cfg = protocol["settings"].copy()
    for pol in ("native","fixed","sarathi","deadline","free","class","slots","reserve"):
        scores = []
        for par in GRID[pol]:
            values = []
            for seed in protocol["dev_seeds"]:
                for stream in ("heavy-burst","light-smooth","azure"):
                    for cap in protocol["caps"]:
                        r = evaluate("sim", pol, par, cfg, stream, seed, protocol["dev_n"], "dev",
                                     protocol["primary_rate"], cap, costs, f, None)
                        rec = {"policy": pol, "param": par, "seed": seed, "stream": stream,
                               "cap": cap, **metrics(r)}
                        rows.append(rec)
                        values.append(rec["good"])
            scores.append(statistics.mean(values))
        best[pol] = GRID[pol][scores.index(max(scores))]
        if pol == "deadline":
            cfg["margin"] = best[pol]
    means = {p:statistics.mean(r["good"] for r in rows if r["policy"]==p and r["param"]==best[p])
             for p in POLICIES if p!="reserve"}
    comparator = max(means, key=means.get)
    table(PATH / "development.csv", rows)
    dump(PATH / "frozen.json", {"settings":cfg,"chosen":best,"challenger":comparator,"dev_means":means,
                    "protocol_sha":signature("config/protocol.json"),"profile_sha":signature(PATH/"profile.json"),
                    "calibration_tau":f.percentile,"dev_seconds":time.perf_counter()-started,
                    "code_sha":{x.name:signature(x) for x in sorted(Path("src").glob("*.py"))
                                if x.name in ("engine.py","policy.py","workload.py","model.py","experiment.py")}})
    print("frozen",best,comparator,means,flush=True)


def test(protocol, mode):
    frozen = read(PATH / "frozen.json")
    assert frozen["protocol_sha"] == signature("config/protocol.json")
    assert frozen["profile_sha"] == signature(PATH/"profile.json")
    for name, checksum in frozen["code_sha"].items():
        assert checksum == signature(Path("src")/name), name
    costs = prerequisites()
    f = Forecast(samples("history", range(1,9)), frozen["calibration_tau"])
    model = Model() if mode == "cpu" else None
    n = protocol[f"{mode}_n"]
    for seed in protocol[f"{mode}_seeds"]:
        folder = PATH / "raw" / mode
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / f"{seed}.jsonl.gz"
        if dest.exists():
            continue
        tmp = dest.with_suffix(".partial")
        rng = random.Random(seed + 115)
        if mode == "sim":
            cells = [(s, rate, cap) for s in STREAMS for rate in protocol["rates"] for cap in protocol["caps"]]
        else:
            cells = [(s, rate, cap) for s in protocol["cpu_streams"] for rate in protocol["rates"]
                     for cap in [protocol["primary_cap"]]]
            # Common warm-up before each block, with matched, disjoint development prompts.
            warm = make("heavy-burst", 204, 8, 100, "dev")
            reference(model, warm, 8)
        rng.shuffle(cells)
        with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=3) as out:
            for s, rate, cap in cells:
                order = list(POLICIES)
                rng.shuffle(order)
                for pol in order:
                    r = evaluate(mode,pol,frozen["chosen"][pol],frozen["settings"],s,seed,n,"test",rate,cap,
                                 costs,f,model)
                    out.write(json.dumps(r,separators=(",",":"))+"\n")
        tmp.replace(dest)
        print(mode, seed, "saved", flush=True)


if __name__ == "__main__":
    arg = argparse.ArgumentParser()
    arg.add_argument("phase", choices=["pilot","tune","cpu","sim"])
    phase = arg.parse_args().phase
    if phase == "pilot":
        pilot()
    else:
        protocol = read("config/protocol.json")
        if phase == "tune": tune(protocol)
        else: test(protocol,phase)

