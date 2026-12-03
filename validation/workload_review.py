"""Check split identities and the decision prefix under a counterfactual future stop signal."""
import itertools
import json
import math
import statistics
import sys
from dataclasses import replace
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from experiment import DEFAULT, prerequisites, samples
from engine import run
from policy import Forecast, POLICIES
from workload import make


def main():
    groups={}
    ids={}
    for split,seeds,n in [("history",range(1,9),64),("cal",range(11,16),64),
                          ("dev",range(201,204),32),("test",range(401,409),64)]:
        streams={"history":["light-smooth","heavy-smooth","azure"],"cal":["light-smooth","heavy-smooth","azure"],
                 "dev":["light-smooth","heavy-burst","azure"],"test":["light-smooth","light-burst","heavy-smooth","heavy-burst","azure"]}[split]
        jobs=[j for seq in streams for seed in seeds for j in make(seq,seed,n,100,split)]
        groups[split]={j.row for j in jobs if j.row>=0}
        ids[split]={j.prompt for j in jobs}
    intersections={a+"-"+b:{"source_rows":len(groups[a]&groups[b]),"exact_prompts":len(ids[a]&ids[b])}
                   for a,b in itertools.combinations(groups,2)}
    assert all(x["source_rows"]==0 for x in intersections.values())
    shapes={}
    for name in ("light","heavy"):
        jobs=make(name+"-smooth",401,64,100,"test")
        inputs=[len(j.prompt) for j in jobs]; outputs=[j.limit for j in jobs]
        shapes[name]={"mean_input":statistics.mean(inputs),"mean_output":statistics.mean(outputs),
                      "support_input":sorted(set(inputs)),"support_output":sorted(set(outputs)),
                      "correlation":statistics.correlation(inputs,outputs)}
    # Only stop counts change. Every selected batch up to and including the first affected
    # emission must be identical; future decisions legitimately see different survivors.
    jobs=make("heavy-burst",211,8,120,"dev")
    changed=[replace(j,limit=j.limit+7) for j in jobs]
    cfg={**DEFAULT,"capacity":16,"rate":120,"timeout_ms":1000}
    forecast=Forecast(samples("history",range(1,9)),.7)
    report={}
    for policy,param in zip(POLICIES,(64,24,24,1.,.25,.5,2,.5)):
        a,b=[run(tr,"sim",policy,param,cfg,*prerequisites(),forecast) for tr in (jobs,changed)]
        first=min(row[6] for row in a["requests"])
        steps=[s for s in a["steps"] if s[0]<first-1e-6]
        assert steps and [[*s[:9],s[10]] for s in steps]==[[*s[:9],s[10]] for s in b["steps"][:len(steps)]]
        report[policy]=len(steps)
    data=dict(split_overlap=intersections,shapes=shapes,same_decision_prefix_steps=report)
    path=Path("results/review/workload-check.json");path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(data))

if __name__=="__main__": main()

