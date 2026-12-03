"""Recompute archived evidence or rerun the frozen experiment in an isolated directory."""
import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_inputs():
    for line in (ROOT / "config/archive.sha256").read_text(encoding="utf-8").splitlines():
        digest, rel = line.split("  ",1)
        if sha(ROOT / rel) != digest:
            raise ValueError(f"Archive checksum mismatch: {rel}")


def run(args,cwd,**kw):
    return subprocess.run(args,cwd=cwd,check=True,**kw)


def lean_check(work):
    lake=shutil.which("lake")
    if not lake and os.name=="nt":
        binpath=Path(os.environ["LOCALAPPDATA"])/"codex-math-tools/lean-4.19.0-windows/bin"
        if (binpath/"lake.exe").exists():
            os.environ["PATH"]=str(binpath)+os.pathsep+os.environ["PATH"]
            lake=str(binpath/"lake.exe")
    if not lake:
        raise RuntimeError("Install Lean 4.19.0 with elan, then run this command again.")
    base=work/"formal"
    version=run([lake,"env","lean","--version"],base,capture_output=True).stdout.decode("utf-8")
    if "version 4.19.0" not in version:
        raise RuntimeError("The Lean project is pinned to 4.19.0.")
    result=run([lake,"build"],base,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (work/"results/lean-build.log").write_bytes(result.stdout)
    src=(base/"Reserve.lean").read_text(encoding="utf-8")
    assert not re.search(r"\b(sorry|admit|axiom)\b",src)
    axioms=run([lake,"env","lean","Reserve.lean"],base,capture_output=True).stdout.decode("utf-8")
    assert "Reserve.pickedFits" in axioms and "Reserve.currentBatch" in axioms
    for ax in re.findall(r"depends on axioms: \[([^\]]*)\]",axioms):
        assert set(ax.split(", ")).issubset({"propext","Quot.sound","Classical.choice"})
    probe=run([lake,"env","lean","--run","Probe.lean"],base,capture_output=True)
    check=run([PY,"src/compare_lean.py"],work,input=probe.stdout,capture_output=True)
    (work/"results/lean-differential.log").write_bytes(check.stdout)
    print(axioms.strip(),check.stdout.decode().strip(),sep="\n")


def compare_table(a,b):
    with a.open(newline="",encoding="utf-8") as f, b.open(newline="",encoding="utf-8") as g:
        x,y=list(csv.DictReader(f)),list(csv.DictReader(g))
    assert len(x)==len(y),(a,len(x),len(y))
    for u,v in zip(x,y):
        assert u.keys()==v.keys()
        for k in u:
            if u[k]!=v[k]:
                import math
                assert math.isclose(float(u[k]),float(v[k]),rel_tol=1e-10,abs_tol=1e-9),(a,k,u[k],v[k])


def prepare(work,rerun):
    for name in ("src","config","data","formal","validation"):
        shutil.copytree(ROOT/name,work/name,ignore=shutil.ignore_patterns("__pycache__",".lake"))
    (work/"results").mkdir()
    (work/"paper").mkdir()
    for name in ("profile.json","calibration.json","frozen.json"):
        shutil.copyfile(ROOT/"results"/name,work/"results"/name)
    if not rerun:
        def link_or_copy(src,dst):
            try: os.link(src,dst)
            except OSError: shutil.copyfile(src,dst)
        shutil.copytree(ROOT/"results/raw",work/"results/raw",copy_function=link_or_copy)


def verify(work, rerun, with_figure):
    prepare(work,rerun)
    run([PY,"data/get.py"],work)
    run([PY,"src/checks.py"],work)
    lean_check(work)
    if rerun:
        for mode in ("cpu","sim"):
            run([PY,"-u","src/experiment.py",mode],work)
    run([PY,"src/audit.py","--reference"],work)
    run([PY,"src/capacity_interval.py"],work)
    run([PY,"src/paper_data.py"],work)
    run([PY,"src/data_info.py"],work)
    if with_figure:
        run([PY,"src/figure.py"],work)
        if not rerun:
            assert sha(work/"paper/goodput.pdf")==sha(ROOT/"paper/goodput.pdf"), "Use the pinned figure environment for byte-exact regeneration."
            print("Regenerated the vector figure from per-run values and matched its SHA-256.")
    oracle=json.loads((work/"results/upstream-audit.json").read_text())
    assert oracle["different_tokens"]==0
    if not rerun:
        for name in ("runs","cells","paired","capacity","capacity-interval","workload-checksums"):
            compare_table(work/f"results/{name}.csv",ROOT/f"results/{name}.csv")
        for name in ("numbers.tex","main-rows.tex","sim-rows.tex","mechanism-rows.tex"):
            assert (work/"paper"/name).read_text()==(ROOT/"paper"/name).read_text()
        run([PY,"validation/review_repeat.py"],ROOT)
        print("Recomputed all 3,072 run summaries, paired intervals, frontiers and paper tables.")
    verdict=json.loads((work/"results/decision.json").read_text())
    print("Primary superiority criterion passed:",verdict["passed"])
    if rerun: print("Fresh measured runs and evidence:",work)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rerun",action="store_true",help="Run all 512 CPU and 2,560 simulation trials anew.")
    parser.add_argument("--figure",action="store_true",help="Also regenerate the figure from the raw records (pinned plotting environment).")
    args=parser.parse_args()
    check_inputs()
    if args.rerun:
        base=ROOT/"reproductions";base.mkdir(exist_ok=True)
        verify(Path(tempfile.mkdtemp(dir=base,prefix="run-")),True,args.figure)
    else:
        base=ROOT/".work";base.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base,prefix="verify-") as temp:
            verify(Path(temp),False,args.figure)

