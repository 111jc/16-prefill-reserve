import json
import os
import sys
from itertools import product
from pathlib import Path
for env in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[env]="1"
from experiment import DEFAULT, prerequisites, samples
from engine import run, reference
from model import Model, Pool
from policy import Forecast, POLICIES, charge, choose, fits, View
from workload import Job, make


def main():
    model=Model()
    f=Forecast(samples("history", range(1,9)), .9)
    costs=prerequisites()
    count=0
    for b,p,c,free,d,h in product((1,2,4,8),range(17),range(10),range(8),range(5),range(4)):
        before=set(i//b for i in range(p))
        delta=len(set(i//b for i in range(p+c))-before)
        assert charge(p,c,b)==delta
        assert fits(free,d,charge(p,c,b),h)==(len(list(range(free)))>=d+delta+h)
        count+=1
    # Explicit zero-headroom, last-slot, below/at/above-bound cases, then future growth.
    assert charge(7,1,8)==0 and charge(8,1,8)==1
    assert fits(2,1,1,0) and not fits(2,1,1,1)
    v=View(0,8,1,8,0.); p=View(1,16,0,0,0.)
    c,d,held,qs=choose("reserve",.5,free=1,capacity=16,block=8,active=[v],pending=p,
                        left=16,now=0,slo=6,cost=costs[0],forecast=f,margin=1,residents=1)
    assert (c,d,held)==(0,1,0) and qs
    # Fragmented, freed, reused physical page table.
    pool=Pool(3,2);pool.grow(8,2);pool.grow(9,2);pool.grow(8,4)
    assert pool.slots(8,4)==[0,1,4,5]
    pool.release(9);pool.grow(8,6)
    assert pool.slots(8,6)==[0,1,4,5,2,3]
    # Same prefix and g seen by the scheduler no matter which externally forced stop follows.
    assert "limit" not in View.__dataclass_fields__ and "output" not in View.__dataclass_fields__
    synthetic=[make(s,201,32,100,"dev") for s in ("light-smooth","heavy-smooth","light-burst","heavy-burst")]
    assert all(sum(len(j.prompt) for j in tr)==32*24 and sum(j.limit for j in tr)==32*12 for tr in synthetic)
    assert [j.at for j in synthetic[0]]==[j.at for j in synthetic[1]]
    assert [j.at for j in synthetic[2]]==[j.at for j in synthetic[3]]
    jobs=make("heavy-burst",201,8,110,"dev")
    expected=reference(model,jobs,8)
    result={}
    for kind,param in zip(POLICIES,[64,24,24,1,.25,.25,4,.25]):
        r=run(jobs,"cpu",kind,param,{**DEFAULT,"capacity":16,"rate":110,"timeout_ms":10000},
              *costs,f,model)
        for i,row in enumerate(r["requests"]):
            assert row[7]=="done" and row[10]==expected[i]
        result[kind]=sum(x[8] for x in r["requests"])
    # Deterministic boundary examples use synthetic time and the physical block allocator.
    toy=[Job(0,0.,(1,)*17,1),Job(1,0.,(1,)*8,1),Job(2,0.,(1,)*8,1)]
    r=run(toy,"sim","native",64,{**DEFAULT,"capacity":2,"queue":1,"rate":100},
          *costs,f)
    assert [x[7] for x in r["requests"]]==["rejected","done","rejected"]
    short=run([Job(0,0.,(1,)*8,13)],"sim","deadline",1,{**DEFAULT,"capacity":2,"rate":100,
              "timeout_ms":.001},*costs,f)
    assert short["requests"][0][7]=="timeout"
    # Unknown output past the physical singleton limit is charged as a terminal failure.
    over=run([Job(0,0.,(1,)*8,13)],"sim","deadline",1,{**DEFAULT,"capacity":2,"rate":100},*costs,f)
    assert over["requests"][0][7]=="capacity"
    print(json.dumps(dict(enumerated=count, development_output_requests=len(jobs)*len(POLICIES),
                          preempts=result, boundary=["allocator reuse","future exhaustion","timeout","refusal",
                          "fixed means","hidden stop","one-token output"]),indent=2))


if __name__=="__main__":
    main()

