"""Build both IEEEtran papers with Tectonic or an installed XeLaTeX/BibTeX stack."""
import os
import shutil
import subprocess
from pathlib import Path

paper=Path(__file__).resolve().parent
root=paper.parent
local_tool=root/".work/tools"/("tectonic.exe" if os.name=="nt" else "tectonic")
tect=os.environ.get("TECTONIC") or (str(local_tool) if local_tool.is_file() else shutil.which("tectonic"))
bundle=os.environ.get("TECTONIC_BUNDLE")
if not bundle and (root/".work/texbundle/SHA256SUM").is_file():
    bundle=str(root/".work/texbundle")
# Freeze the PDF creation timestamp for this edition; inputs and typography remain explicit.
environment={**os.environ,"SOURCE_DATE_EPOCH": "1796256000"}
for lang in ("en","zh"):
    base="paper-"+lang
    log=root/"results"/f"build-{lang}.log"
    with log.open("wb") as out:
        if tect:
            cmd=[tect]+(["-b",bundle] if bundle else [])+["--keep-logs","--keep-intermediates","--print",base+".tex"]
            cmds=[cmd]
        elif shutil.which("latexmk"):
            cmds=[["latexmk","-xelatex","-interaction=nonstopmode","-halt-on-error",base+".tex"]]
        else:
            cmds=[["xelatex","-interaction=nonstopmode","-halt-on-error",base+".tex"],
                  ["bibtex",base],["xelatex","-interaction=nonstopmode","-halt-on-error",base+".tex"],
                  ["xelatex","-interaction=nonstopmode","-halt-on-error",base+".tex"]]
        for cmd in cmds:
            subprocess.run(cmd,cwd=paper,check=True,env=environment,stdout=out,stderr=subprocess.STDOUT)
    texlog=(paper/(base+".log")).read_text(encoding="utf-8",errors="replace")
    if any(s in texlog for s in ["Overfull \\","Missing character:","undefined references","There were undefined citations"]):
        raise ValueError("Inspect final TeX log: "+base)
    print(paper/(base+".pdf"))

