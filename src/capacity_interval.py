"""Descriptive, paired cluster bootstrap for the discrete CPU capacity boundary."""
import csv
import random
from collections import defaultdict
from pathlib import Path
from experiment import read, table
from workload import qrank

def main():
    cfg=read("config/protocol.json")
    seeds=cfg["cpu_seeds"]; rates=cfg["rates"]
    raw=list(csv.DictReader(open("results/runs.csv",newline="")))
    rows=[]
    for stream in cfg["cpu_streams"]:
        ok={(r["policy"],int(r["seed"]),int(r["rate"])):int(r["valid"]) for r in raw
            if r["mode"]=="cpu" and r["stream"]==stream and int(r["cap"])==cfg["primary_cap"]}
        base=read("results/frozen.json")["challenger"]
        def boundary(kind,ids):
            limit=0
            for rate in rates:
                if sum(ok[kind,s,rate] for s in ids)<.90*len(ids)*cfg["cpu_n"]:
                    break
                limit=rate
            return limit
        rng=random.Random(1635)
        samples=[]
        for _ in range(5000):
            ids=rng.choices(seeds,k=len(seeds))
            p=boundary("reserve",ids); b=boundary(base,ids)
            samples.append((p,b,p-b))
        for i,(name,point) in enumerate(zip(("reserve",base,"difference"),
                [boundary("reserve",seeds),boundary(base,seeds),boundary("reserve",seeds)-boundary(base,seeds)])):
            v=[x[i] for x in samples]
            rows.append(dict(stream=stream,policy=name,point=point,lo=qrank(v,.025),hi=qrank(v,.975),
                             sentinel_count=sum(x==0 for x in v) if i<2 else ""))
    table(Path("results/capacity-interval.csv"),rows)

if __name__=="__main__": main()

