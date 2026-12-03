"""Shared bilingual numerical macros and table bodies, derived only from published CSVs."""
import csv
import json
import statistics as st
from pathlib import Path
from experiment import read, dump, POLICIES

def fetch(name):
    with open(f"results/{name}.csv",newline="") as f: return list(csv.DictReader(f))

def main():
    cell=fetch("cells"); pairs=fetch("paired"); caps=fetch("capacity")
    spec=read("config/protocol.json"); frozen=read("results/frozen.json"); audit=read("results/audit.json")
    prim={"mode":"cpu","cap":str(spec["primary_cap"]),"rate":str(spec["primary_rate"]),"stream":spec["primary_stream"]}
    def row(rows,**k):
        out=[r for r in rows if all(r[n]==str(v) for n,v in k.items())]; assert len(out)==1,(k,len(out))
        return out[0]
    def p(rows,pol,**over):
        return row(rows,**{**prim,"policy":pol,**over})
    names=dict(native="N",fixed="X",sarathi="S",deadline="D",free="F",slots="L",**{"class":"C"},reserve="R")
    cap=lambda s,pol: row(caps,mode="cpu",cap=prim["cap"],stream=s,policy=pol)["frontier"]
    cmp=frozen["challenger"]; r=p(cell,"reserve"); b=p(cell,cmp); d=p(pairs,cmp)
    cpu_others=[p(cell,k) for k in POLICIES if k!="reserve"]
    strongest=max(cpu_others,key=lambda x:float(x["good"]))
    alt=p(pairs,strongest["policy"])
    def fmt(n,places=2): return f"{float(n):.{places}f}"
    def pc(n): return fmt(100*float(n),1)
    def sign(n,places=2): return f"{float(n):+.{places}f}"
    nums={}
    nums["Greserve"],nums["Gclass"]=fmt(r["good"]),fmt(b["good"])
    nums["Diff"],nums["Rel"],nums["Lower"],nums["Upper"]=sign(d["good_diff"]),sign(d["relative_good_pct"],1),fmt(d["good_lo"]),fmt(d["good_hi"])
    nums["ShortDiff"],nums["ShortL"],nums["ShortH"]=[sign(100*float(d[x]),1) for x in ("short_ok_diff","short_ok_lo","short_ok_hi")]
    nums["AltG"],nums["AltD"],nums["AltL"],nums["AltH"]=fmt(strongest["good"]),sign(alt["good_diff"]),fmt(alt["good_lo"]),fmt(alt["good_hi"])
    azure=p(pairs,cmp,stream="azure")
    nums["AzG"],nums["AzBase"]=fmt(p(cell,"reserve",stream="azure")["good"]),fmt(p(cell,cmp,stream="azure")["good"])
    nums["AzDiff"],nums["AzLo"],nums["AzHi"]=sign(azure["good_diff"]),fmt(azure["good_lo"]),fmt(azure["good_hi"])
    nums["HeavyCap"],nums["HeavyBase"],nums["AzCap"],nums["AzCapBase"]=[cap(s,k) for s,k in [(prim["stream"],"reserve"),(prim["stream"],cmp),("azure","reserve"),("azure",cmp)]]
    nums["CovR"],nums["CovC"],nums["HeldCov"],nums["SLOFail"],nums["EvictR"]=[pc(z) for z in [r["forecast_cover"],b["forecast_cover"],r["physical_cover"],r["violation"],r["preempt_rate"]]]
    nums["OutR"],nums["OutC"]=fmt(r["out_tok_s"],1),fmt(b["out_tok_s"],1)
    nums["PhaseR"],nums["PhaseC"]=fmt(r["decision_us"],1),fmt(b["decision_us"],1)
    nums["QwaitR"],nums["QwaitC"]=fmt(r["queue95"],1),fmt(b["queue95"],1)
    nums["CalTime"]=fmt(read("results/calibration.json")["seconds"],2)
    nums["ProfTime"]=fmt(read("results/profile.json")["wall_seconds"],2)
    nums["TuneTime"]=fmt(frozen["dev_seconds"],2)
    nums["WallCPU"]=fmt(audit["in_run_wall_seconds"]["cpu"],1)
    for k,i in (("OutputChecks","cpu_output_sequences"),("TokenChecks","cpu_emitted_tokens"),("AllSteps","steps_checked")):
        nums[k]=f"{audit[i]:,}"
    nums["CalCov"]=pc(next(x["coverage"] for x in read("results/calibration.json")["rows"] if x["tau"]==frozen["calibration_tau"]))
    oracle=read("results/upstream-audit.json");nums["OracleTokens"]=f"{oracle['tokens']:,}"
    order=["native","fixed","sarathi","deadline","slots","free","class","reserve"]
    def writetex(name, lines):
        macros={"main-rows.tex":"mainRows","mechanism-rows.tex":"mechanismRows","sim-rows.tex":"simRows"}
        if name in macros:
            lines=[chr(92)+"newcommand{"+chr(92)+macros[name]+"}{%"]+lines+["}"]
        Path("paper/"+name).write_text("\n".join(lines)+"\n",encoding="utf-8")
    writetex("numbers.tex",[chr(92)+"newcommand{"+chr(92)+k+"}{"+v+"}" for k,v in nums.items()])
    mainrows=[]; mechanisms=[]
    for pol in order:
        v=p(cell,pol)
        lab=names[pol] if pol!="reserve" else r"\textbf{R}"
        mainrows.append(" & ".join([lab,fmt(v["good"]),fmt(v["throughput"]),pc(v["attain"]),
                                    fmt(v["ttft95"],1),fmt(v["itl95"],1)])+r" \\")
        if pol in ["deadline","free","class","reserve","slots"]:
            mechanisms.append(" & ".join([lab,fmt(v["active_busy"],2),fmt(v["avg_hold"],2),
                 fmt(v["preempts"],2),fmt(v["replay"],1),fmt(v["queue95"],1)])+r" \\")
    writetex("main-rows.tex",mainrows);writetex("mechanism-rows.tex",mechanisms)
    sim=[]
    for s in ("light-smooth","light-burst","heavy-smooth","heavy-burst","azure"):
        name={"light-smooth":"LS","light-burst":"LB","heavy-smooth":"HS","heavy-burst":"HB","azure":"AZ"}[s]
        a=p(cell,"reserve",stream=s,mode="sim");c=p(cell,cmp,stream=s,mode="sim")
        i=p(pairs,cmp,stream=s,mode="sim"); wide=p(pairs,cmp,stream=s,mode="sim",cap=48)
        sim.append(" & ".join([name,fmt(c["good"]),fmt(a["good"]),
            f"{float(i['good_diff']):+.2f}",f"[{fmt(i['good_lo'])}, {fmt(i['good_hi'])}]",
            fmt(wide["good_diff"])])+r" \\")
    writetex("sim-rows.tex",sim)
    verdict=bool(float(d["good_lo"])>spec["minimum_goodput_delta_req_s"] and
                 float(d["short_ok_lo"])>=-.02 and audit["mismatched_sequences"]==0 and
                 all(float(r["good"])>float(x["good"]) for x in cpu_others))
    dump(Path("results/decision.json"),{"comparator":cmp,"test_best_alternative":strongest["policy"],
         "passed":verdict,"goodput_lower":float(d["good_lo"]),"short_lower":float(d["short_ok_lo"]),
         "output_mismatches":audit["mismatched_sequences"],"numbers":nums})

if __name__=="__main__": main()

