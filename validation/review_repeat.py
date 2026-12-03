"""Reproduce the report's repeat-measurement paragraph from its published CPU event logs."""
import argparse
import csv
import gzip
import json
import math
import statistics as st
from pathlib import Path
from claim_check import independent_run, run_key, load_csv


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args()
    base=Path("results/review")
    rows={run_key(r):r for r in load_csv(base/"repeat-runs.csv") if r["mode"]=="cpu"}
    raw={}
    tokens=0
    for path in sorted((base/"raw-cpu").glob("*.gz")):
        with gzip.open(path,"rt",encoding="utf-8") as f:
            for line in f:
                r=json.loads(line)
                key=("cpu",r["stream"],r["cfg"]["capacity"],r["cfg"]["rate"],r["seed"],r["policy"])
                assert key not in raw
                obs=independent_run(r);raw[key]=obs
                tokens+=sum(len(request[11]) for request in r["requests"])
                assert all(math.isclose(v,float(rows[key][k]),rel_tol=1e-10,abs_tol=1e-9) for k,v in obs.items())
    assert len(raw)==512 and rows.keys()==raw.keys()
    nums={}
    for stream,prefix in (("heavy-burst","Review"),("azure","ReviewAZ")):
        values={}
        for policy in ("class","reserve"):
            values[policy]=[raw["cpu",stream,16,100,i,policy]["good"] for i in range(401,409)]
        deltas=[r-c for r,c in zip(values["reserve"],values["class"])]
        d=st.mean(deltas);h=2.3646242515927844*st.stdev(deltas)/math.sqrt(8)
        nums[prefix+"R"]=f'{st.mean(values["reserve"]):.2f}'
        nums[prefix+"C"]=f'{st.mean(values["class"]):.2f}'
        nums[prefix+("Delta" if stream=="heavy-burst" else "Diff")]=f'{d:+.2f}'
        nums[prefix+"Lo"]=f'{d-h:.2f}'
        nums[prefix+"Hi"]=f'{d+h:.2f}'
    nums.update(ReviewOffered=f'{sum(r["n"] for r in raw.values()):,}',
                ReviewDone=f'{sum(r["done"] for r in raw.values()):,}', ReviewTokens=f"{tokens:,}")
    for key,path in (("ReviewProfile",base/"posthoc-profile.json"),
                     ("OriginalProfile",Path("results/profile.json"))):
        profile=json.loads(path.read_text(encoding="utf-8"))
        nums[key]=f'{profile["p50"]["0,32"]:.2f}'
    tex="".join(chr(92)+"newcommand{"+chr(92)+k+"}{"+v+"}\n" for k,v in nums.items())
    target=Path("paper/review-numbers.tex")
    if args.write: target.write_bytes(tex.encode())
    else: assert target.read_text(encoding="utf-8")==tex
    print("Verified all 512 repeat CPU trials and the bilingual repeat-measurement numbers:",nums)
if __name__=="__main__": main()

