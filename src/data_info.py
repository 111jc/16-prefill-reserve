import csv
import hashlib
import json
import math
import statistics
from pathlib import Path
from experiment import STREAMS,read,table,signature
from workload import make,azure


def main():
    spec=read("config/protocol.json")
    manifest=[]
    for part,seeds,n,streams in [
            ("history",range(1,9),64,["light-smooth","heavy-smooth","azure"]),
            ("cal",range(11,16),64,["light-smooth","heavy-smooth","azure"]),
            ("dev",spec["dev_seeds"],spec["dev_n"],["light-smooth","heavy-burst","azure"]),
            ("test-cpu",spec["cpu_seeds"],spec["cpu_n"],spec["cpu_streams"]),
            ("test-sim",spec["sim_seeds"],spec["sim_n"],STREAMS)]:
        for s in streams:
            for seed in seeds:
                tr=make(s,seed,n,100,part.split("-")[0])
                d=[b.at-a.at for a,b in zip(tr,tr[1:])]
                records=[[j.rid,j.at,list(j.prompt),j.limit,j.row] for j in tr]
                raw=json.dumps(records,separators=(",",":")).encode()
                manifest.append(dict(split=part,stream=s,seed=seed,n=n,rate=100,
                    hash=hashlib.sha256(raw).hexdigest(),row0=tr[0].row,row1=tr[-1].row,
                    p_mean=statistics.mean(len(j.prompt) for j in tr),o_mean=statistics.mean(j.limit for j in tr),
                    p_max=max(len(j.prompt) for j in tr),o_max=max(j.limit for j in tr),
                    gap_cv=statistics.pstdev(d)/statistics.mean(d)))
    table(Path("data/splits.csv"),manifest)
    az=[z for z in manifest if z["stream"]=="azure"]
    parts={part:set(i for z in az if z["split"]==part for i in range(z["row0"],z["row1"]+1))
        for part in ("history","cal","dev","test-cpu","test-sim")}
    for i,a in enumerate(["history","cal","dev"]):
        other=["history","cal","dev"][i+1:]+["test-cpu","test-sim"]
        assert all(parts[a].isdisjoint(parts[b]) for b in other)
    raw=azure()
    for part in ("test-cpu","test-sim"):
        rs=[raw[i] for i in sorted(parts[part])]
        print(part,"source rows",len(rs),"input upper clips",sum(int(r["ContextTokens"])>2560 for r in rs),
              "output upper clips",sum(int(r["GeneratedTokens"])>320 for r in rs))
    print("Weights",signature("data/stories260K.bin"),"Azure",signature("data/azure-source.csv"))


if __name__=="__main__": main()

