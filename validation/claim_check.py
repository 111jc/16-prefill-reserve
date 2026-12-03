"""Independent recomputation of report endpoints. Uses only the Python standard library."""
import csv
import gzip
import hashlib
import json
import math
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path


def load_csv(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def percentile95(samples):
    if not samples:
        return 0.
    return sorted(samples)[(95 * len(samples) + 99) // 100 - 1]


def independent_run(run):
    requests = run["requests"]
    n = len(requests)
    duration = max(n / run["cfg"]["rate"], max(r[6] for r in requests) / 1000)
    passed = short_pass = short_n = 0
    ttf, itl = [], []
    for row in requests:
        timestamps = row[11]
        short = row[2] <= 24
        short_n += short
        if row[7] != "done":
            continue
        gap = percentile95([v-u for u,v in zip(timestamps, timestamps[1:])])
        first = timestamps[0] - row[1]
        good = first <= 85 and gap <= 6
        passed += good
        short_pass += good and short
        ttf.append(first)
        itl.append(gap)
    return {"n":n, "done":len(ttf), "valid":passed, "good":passed/duration,
            "throughput":len(ttf)/duration, "ttft95":percentile95(ttf), "itl95":percentile95(itl),
            "short_ok":short_pass/short_n, "attain":passed/n, "preempts":sum(x[8] for x in requests),
            "replay":sum(x[9] for x in requests),"out_tok_s":sum(len(x[11]) for x in requests)/duration}


def run_key(rec):
    return rec["mode"],rec["stream"],int(rec["cap"]),int(rec["rate"]),int(rec["seed"]),rec["policy"]


def audit(directory, *, replay_digest=False):
    archived={run_key(r):r for r in load_csv(directory/"runs.csv")}
    seen=set()
    clipped, negative=0,0
    totals=Counter()
    cohorts=defaultdict(dict)
    timeline=hashlib.sha256()
    for path in sorted((directory/"raw").glob("*/*.jsonl.gz")):
        with gzip.open(path,"rt",encoding="utf-8") as f:
            for line in f:
                record=json.loads(line)
                mode=record["mode"]
                key=(mode,record["stream"],record["cfg"]["capacity"],record["cfg"]["rate"],
                     record["seed"],record["policy"])
                assert key not in seen
                seen.add(key)
                x=independent_run(record)
                assert all(math.isclose(value,float(archived[key][field]),rel_tol=1e-10,abs_tol=1e-9)
                           for field,value in x.items())
                cohorts[key[:4]+(key[5],)][key[4]]=x
                totals[mode+"_runs"]+=1
                totals[mode+"_arrivals"]+=x["n"]
                totals[mode+"_completions"]+=x["done"]
                totals[mode+"_tokens"]+=sum(len(r[11]) for r in record["requests"])
                totals[mode+"_steps"]+=len(record["steps"])
                totals[mode+"_timeouts"]+=sum(r[7]=="timeout" for r in record["requests"])
                for s in record["steps"]:
                    if s[3]+s[4]+s[5]>s[2]: clipped+=1
                    if min(s[2:7])<0: negative+=1
                    if replay_digest and mode=="sim":
                        s[9]=0  # pop host preprocessing time, which does not advance simulated time
                if replay_digest and mode=="sim":
                    record.pop("run_wall_ms")
                    timeline.update(json.dumps(record,sort_keys=True,separators=(",",":")).encode()+b"\n")
    assert seen==archived.keys() and clipped==0 and negative==0
    intervals={}
    for row in load_csv(directory/"paired.csv"):
        key=(row["mode"],row["stream"],int(row["cap"]),int(row["rate"]))
        paired=[]
        for endpoint in ("good","short_ok"):
            new,old=cohorts[key+("reserve",)],cohorts[key+(row["policy"],)]
            delta=[new[s][endpoint]-old[s][endpoint] for s in sorted(new)]
            assert len(delta)==8
            mean=st.mean(delta)
            width=2.3646242515927844*st.stdev(delta)/math.sqrt(8)
            vals=[mean,mean-width,mean+width]
            assert all(math.isclose(x,float(row[f"{endpoint}_{s}"]),abs_tol=1e-8)
                       for x,s in zip(vals,("diff","lo","hi")))
            paired.append(vals)
        if key[0]=="cpu" and key[2:]==(16,100) and row["policy"]=="class":
            intervals[key[1]]=paired
    return {"recomputed":dict(totals),"paired_cells":len(load_csv(directory/"paired.csv")),
            "capacity_violations":clipped+negative,"R_minus_C_goodput_and_short_attainment":intervals,
            "sim_timeline_sha256_excluding_host_clocks":timeline.hexdigest() if replay_digest else None}


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat",type=Path,help="Results directory of an independently timed complete repeat")
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    result={"archived":audit(Path("results"),replay_digest=bool(args.repeat))}
    if args.repeat:
        result["repeat"]=audit(args.repeat,replay_digest=True)
        assert result["archived"]["sim_timeline_sha256_excluding_host_clocks"]==result["repeat"]["sim_timeline_sha256_excluding_host_clocks"]
        result["same_simulated_trajectories"]=True
    data=json.dumps(result,indent=2,ensure_ascii=False)
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(data+"\n",encoding="utf-8")
    else: print(data)

if __name__=="__main__": main()

