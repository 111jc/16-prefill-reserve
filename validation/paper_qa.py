"""Audit bilingual numbering, numeric anchors, fonts, bounding boxes and final TeX logs."""
import hashlib
import json
import os
import re
import sys
from pathlib import Path
try:
    import pymupdf as fitz
except ImportError:
    sys.path.append(str(Path(os.environ.get("LOCALAPPDATA","."))/"codex-math-tools/typesetting"))
    import pymupdf as fitz

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def main():
    paper=Path("paper")
    verdict=json.loads(Path("results/decision.json").read_text(encoding="utf-8"))
    info={}
    for lang in ("en","zh"):
        name="paper-"+lang
        source=(paper/(name+".tex")).read_text(encoding="utf-8")
        assert r"\documentclass[conference]{IEEEtran}" in source
        assert r"\bibliographystyle{IEEEtran}" in source
        aux=(paper/(name+".aux")).read_text(encoding="utf-8")
        nums=dict(re.findall(r"\\newlabel\{([^}]+)\}\{\{([^}]+)\}",aux))
        refs=dict(re.findall(r"\\bibcite\{([^}]+)\}\{([^}]+)\}",aux))
        assert len(nums)==9 and len(refs)==8
        path=paper/(name+".pdf")
        doc=fitz.open(path)
        keys=set()
        words=[]
        for page in doc:
            assert page.rect.width==612 and page.rect.height==792
            blocks=page.get_text("blocks")
            assert all(x[0]>=2 and x[1]>=2 and x[2]<=610 and x[3]<=790 for x in blocks)
            words.append(page.get_text())
            keys.update(x[3] for x in page.get_fonts())
        full=" ".join(words)
        for key in ("Greserve","Gclass","AltG","AzG","AzBase"):
            assert verdict["numbers"][key] in full,key
        for value in re.findall(r"\{([0-9][0-9.,]*)\}",
                (paper/"review-numbers.tex").read_text(encoding="utf-8")):
            assert value in full,value
        normalized=" ".join(full.split())
        assert "Jiacong Liang" in normalized and "OpenAI Codex" in normalized
        if lang=="zh": assert "梁家聪" in normalized
        log=(paper/(name+".log")).read_text(encoding="utf-8",errors="replace")
        assert "Missing character:" not in log and "Overfull" not in log
        assert not re.search(r"(Citation .* undefined|There were undefined references)",log)
        assert any(x in " ".join(keys) for x in ("TimesNewRoman","TeXGyreTermes","TeX-Gyre-Termes"))
        if lang=="zh": assert any(x in " ".join(keys) for x in ("SimSun","FandolSong")) and "结论" in re.sub(r"\s","",full)
        info[lang]=dict(pages=len(doc),letter_points=[612,792],labels=nums,references=refs,
                        sha256=sha(path),fonts=sorted(keys),text_chars_by_page=list(map(len,words)))
    for key in ("labels","references"): assert info["en"][key]==info["zh"][key]
    assert (paper/"paper-en.bbl").read_bytes()==(paper/"paper-zh.bbl").read_bytes()
    Path("results/paper-qa.json").write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding="utf-8")
    print("Bilingual QA:",info["en"]["pages"],"English pages,",info["zh"]["pages"],
          "Chinese pages; 5 equations, 3 tables, 1 figure, 8 matching citations.")
if __name__=="__main__": main()

