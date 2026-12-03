"""Rederive all reported endpoints and verify paired inputs, memory, and output events."""
import gzip
import json
import math
import os
import statistics as st
from collections import defaultdict
from pathlib import Path

from experiment import PATH, POLICIES, STREAMS, dump, metrics, read, signature, table
from policy import charge
from workload import digest, make

# Two-sided 0.975 Student-t critical value for the pre-specified eight paired runs.
T7 = 2.3646242515927844


def interval(v):
    assert len(v) == 8
    m = st.mean(v)
    half = T7 * st.stdev(v) / math.sqrt(len(v))
    return m, m-half, m+half


def load_reference(make_new):
    import subprocess
    from engine import reference
    from model import Model
    if not make_new:
        return read(PATH / "reference.json")
    protocol = read("config/protocol.json")
    model = Model()
    result, all_jobs, local = {}, [], []
    for s in protocol["cpu_streams"]:
        for seed in protocol["cpu_seeds"]:
            jobs = make(s,seed,protocol["cpu_n"],100,"test")
            ids = reference(model,jobs,protocol["settings"]["block"])
            result[f"{s}:{seed}"] = ids
            all_jobs.extend(jobs)
            local.extend(ids)
    dump(PATH/"reference.json",result)
    # A separate FP32 author implementation with tokenwise serial evaluation.
    import shutil
    cc = shutil.which("gcc") or shutil.which("cc")
    if cc is None:
        raise RuntimeError("A C compiler is needed for the independent FP32 oracle.")
    temp = Path(".work")
    temp.mkdir(exist_ok=True)
    exe = (temp / ("author-oracle.exe" if os.name=="nt" else "author-oracle")).resolve()
    cmd = [cc, "-O2", "-std=gnu11","validation/oracle.c"]
    if os.name=="nt":
        cmd += ["validation/upstream/win.c", "-D_CRT_SECURE_NO_WARNINGS"]
    cmd += ["-o",str(temp / exe.name),"-lm"]
    subprocess.run(cmd,check=True)
    inputs = "".join(f"{len(j.prompt)} {j.limit} " + " ".join(map(str,j.prompt))+"\n" for j in all_jobs)
    outs = subprocess.run([exe,"data/stories260K.bin"],input=inputs,text=True,capture_output=True,check=True)
    outputs = [list(map(int,line.split())) for line in outs.stdout.splitlines()]
    assert len(outputs)==len(local) and all(len(o)==len(a) for o,a in zip(outputs,local))
    mismatches = [(i,j,x,y) for i,(a,b) in enumerate(zip(outputs,local))
                  for j,(x,y) in enumerate(zip(a,b)) if x!=y]
    dump(PATH/"upstream-audit.json",{"requests":len(local),"tokens":sum(map(len,local)),
         "different_tokens":len(mismatches),"mismatches":mismatches,
         "reference_sha256":signature(PATH/"reference.json"),"compiler":subprocess.check_output([cc,"--version"],text=True).splitlines()[0],
         "upstream_sha256":signature("validation/upstream/run.c")})
    return result


def main(mode="both", new_ref=False):
    spec = read("config/protocol.json")
    frozen = read(PATH/"frozen.json")
    refs = load_reference(new_ref) if mode in ("cpu","both") else {}
    runs, checksums = [], []
    exact, tokens, dones, nsteps, failed = 0, 0, 0, 0, 0
    blocks_checked = 0
    groups = defaultdict(dict)
    timings = defaultdict(float)
    splitrows = []
    for backend in (("cpu","sim") if mode=="both" else (mode,)):
        n=spec[f"{backend}_n"]
        streams = spec["cpu_streams"] if backend=="cpu" else STREAMS
        caps = [spec["primary_cap"]] if backend=="cpu" else spec["caps"]
        expected = {(s,k,r,b) for s in streams for k in POLICIES for r in spec["rates"] for b in caps}
        for seed in spec[f"{backend}_seeds"]:
            raw=PATH/"raw"/backend/f"{seed}.jsonl.gz"
            seen=set(); traces={}
            checksums.append({"file":raw.as_posix(),"sha256":signature(raw)})
            with gzip.open(raw,"rt",encoding="utf-8") as f:
                for line in f:
                    item=json.loads(line); cfg=item["cfg"]
                    stream,pol,rate,cap=item["stream"],item["policy"],cfg["rate"],cfg["capacity"]
                    key=(stream,pol,rate,cap)
                    assert key not in seen and item["mode"]==backend and item["seed"]==seed
                    assert item["param"]==frozen["chosen"][pol]
                    assert all(cfg[k]==v for k,v in frozen["settings"].items())
                    seen.add(key)
                    if (stream,rate) not in traces:
                        traces[stream,rate]=make(stream,seed,n,rate,"test")
                    jobs=traces[stream,rate]
                    assert len(item["requests"])==len(jobs)
                    for row,j in zip(item["requests"],jobs):
                        rid,at,p,o,idx,start,end,status,ev,rec,ids,ts=row
                        assert (rid,at,p,o,idx)==(j.rid,j.at,len(j.prompt),j.limit,j.row)
                        assert status in ("done","timeout","rejected","capacity")
                        assert all(t>=at for t in ts) and all(a<b for a,b in zip(ts,ts[1:]))
                        assert len(ts)<=o and (len(ts)==o)==(status=="done")
                        if backend=="cpu":
                            assert len(ids)==len(ts)
                            want=refs[f"{stream}:{seed}"][rid]
                            failed+=ids!=want[:len(ids)]
                            exact+=1;tokens+=len(ids);dones+=status=="done"
                    assert math.isclose(item["horizon_ms"],max(n*1000/rate,max(x[6] for x in item["requests"])),abs_tol=1e-8)
                    for t,u,free,d,a,h,c,pend,res,cost,active in item["steps"]:
                        assert 0<=d+a+h<=free<=cap and u>=t and res<=cfg["slots"]
                        assert d==sum(charge(x[2],1,cfg["block"]) for x in active)
                        assert len(active)+c<=64
                        if backend=="cpu": nsteps+=1
                        blocks_checked+=1
                    measurements=metrics(item)
                    row=dict(mode=backend,stream=stream,cap=cap,rate=rate,seed=seed,policy=pol,**measurements)
                    timings[backend]+=item["run_wall_ms"]/1000
                    runs.append(row)
                    groups[(backend,stream,cap,rate,pol)][seed]=row
            assert seen==expected,(len(seen),len(expected))
            for (s,rate),jobs in sorted(traces.items()):
                import hashlib
                payload=json.dumps([[j.rid,j.at,j.limit,j.row,list(j.prompt)] for j in jobs],separators=(",",":")).encode()
                splitrows.append(dict(mode=backend,split="test",stream=s,seed=seed,n=n,rate=rate,
                       first_source_row=jobs[0].row,last_source_row=jobs[-1].row,
                       sha256=hashlib.sha256(payload).hexdigest()))
    dest=PATH if mode=="both" else PATH/mode
    table(dest/"runs.csv",runs)
    table(dest/"workload-checksums.csv",splitrows)
    table(dest/"raw-checksums.csv",checksums)
    cells,paired,capacity=[],[],[]
    for (backend,stream,cap,rate,pol),byseed in sorted(groups.items()):
        key=dict(mode=backend,stream=stream,cap=cap,rate=rate,policy=pol)
        rr=list(byseed.values())
        avg={k:st.mean(x[k] for x in rr if x[k] is not None) for k in measurements if any(x[k] is not None for x in rr)}
        for name,den,num in (("forecast_cover","predictions","hits"),("physical_cover","risk_steps","cover_steps")):
            s=sum(x[den] for x in rr)
            avg[name]=sum(x[num] for x in rr)/s if s else None
        avg["violation"]=1-avg["attain"]
        avg["preempt_rate"]=avg["preempted"]/avg["n"]
        cells.append({**key,**avg})
        if pol=="reserve": continue
        proposed=groups[(backend,stream,cap,rate,"reserve")]
        stats={}
        for met in ("good","short_ok","attain","throughput","preempts","replay","active_busy","ttft95","itl95"):
            m,l,h=interval([proposed[i][met]-byseed[i][met] for i in sorted(byseed)])
            stats.update({met+"_diff":m,met+"_lo":l,met+"_hi":h})
        stats["relative_good_pct"]=100*stats["good_diff"]/avg["good"] if avg["good"] else None
        paired.append({**key,**stats})
    for backend,stream,cap,pol in sorted(set((r["mode"],r["stream"],r["cap"],r["policy"]) for r in cells)):
        frontier=0; progression=[]
        for rate in spec["rates"]:
            rr=groups[(backend,stream,cap,rate,pol)].values()
            fraction=sum(x["valid"] for x in rr)/sum(x["n"] for x in rr); progression.append(fraction)
        for rate,frac in zip(spec["rates"],progression):
            if frac<.9: break
            frontier=rate
        capacity.append(dict(mode=backend,stream=stream,cap=cap,policy=pol,frontier=frontier,
                        **{f"attain_{r}":x for r,x in zip(spec["rates"],progression)}))
    table(dest/"cells.csv",cells);table(dest/"paired.csv",paired);table(dest/"capacity.csv",capacity)
    dump(dest/"audit.json",{"runs":len(runs),"cpu_output_sequences":exact,"cpu_full_completions":dones,
       "cpu_emitted_tokens":tokens,"mismatched_sequences":failed,"cpu_steps":nsteps,
       "steps_checked":blocks_checked,"in_run_wall_seconds":dict(timings)})
    assert failed==0, f"{failed} output mismatches"


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--mode",choices=("cpu","sim","both"),default="both")
    parser.add_argument("--reference",action="store_true")
    opts=parser.parse_args()
    main(opts.mode,opts.reference)


